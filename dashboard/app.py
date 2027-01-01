"""Bengaluru weather and air quality dashboard. Reads the Parquet export only."""

import os
from pathlib import Path

import altair as alt
import queries
import streamlit as st

DEFAULT = Path(__file__).parent.parent / "data" / "export" / "daily_summary.parquet"
PATH = Path(os.environ.get("PARQUET_PATH", DEFAULT))

st.set_page_config(page_title="Bengaluru weather and air quality", layout="wide")
# Less empty space above the title. Depends on Streamlit's element name.
st.html("<style>[data-testid='stMainBlockContainer'] { padding-top: 2.5rem; }</style>")
st.title("Bengaluru weather and air quality")
st.info(
    "These are **modelled** values, not measurements from a sensor or station. "
    "Data by [Open-Meteo](https://open-meteo.com/) (CC BY 4.0); air quality from "
    "CAMS ensemble data."
)

if not PATH.exists():
    st.warning(f"No export yet at {PATH}. Run the pipeline first.")
    st.stop()

coverage = queries.coverage(PATH)
latest = queries.latest_day(PATH)
first_date, last_date = coverage["first_date"].date(), coverage["last_date"].date()

st.subheader(f"Latest loaded date: {last_date:%d %B %Y}")
st.caption(f"{int(coverage['days']):,} days loaded, from {first_date:%d %B %Y}. Dates are IST.")

columns = st.columns(4)
columns[0].metric("Mean PM2.5 (µg/m³)", f"{latest['pm2_5_mean_ugm3']:.1f}")
columns[1].metric("Mean temperature (°C)", f"{latest['temperature_mean_c']:.1f}")
columns[2].metric("Rainfall (mm)", f"{latest['precipitation_total_mm']:.1f}")
columns[3].metric("Highest hourly US AQI", f"{int(latest['us_aqi_hourly_max'])}")
st.caption("The AQI figure is the highest single hour. It is not an official daily AQI.")

start, end = first_date, last_date
if first_date < last_date:
    start, end = st.slider("Dates to show", first_date, last_date, (first_date, last_date))

st.header("Monthly patterns")
months = queries.monthly(PATH, start, end)
st.markdown(f"**{queries.finding(months, queries.incomplete_months(PATH, start, end))}**")
if months.empty:
    st.caption("No complete month in this selection, so there are no monthly bars.")
else:
    st.caption("Each bar averages the days of complete months only, across years.")
    for column, title, unit in [
        ("pm2_5_mean_ugm3", "Mean PM2.5", "µg/m³"),
        ("temperature_mean_c", "Mean temperature", "°C"),
        ("rain_mm_per_day", "Rainfall per day", "mm"),
    ]:
        st.subheader(f"{title} by month ({unit})")
        st.bar_chart(months, x="month", y=column, x_label="Month", y_label=unit)
    with st.expander("Monthly numbers"):
        st.dataframe(months, hide_index=True)

st.header("Daily trends")
daily = queries.daily(PATH, start, end)

st.subheader("PM2.5, daily and 30-day average (µg/m³)")
names = {"pm2_5_mean_ugm3": "Daily mean", "pm2_5_30_day_avg": "30-day average"}
lines = daily.rename(columns=names).melt("ist_date", list(names.values()), "series", "value")
pm2_5_chart = (
    alt.Chart(lines)
    .mark_line()
    .encode(
        x=alt.X("ist_date:T", title="Date (IST)"),
        y=alt.Y("value:Q", title="µg/m³"),
        color=alt.Color(
            "series:N",
            title=None,
            scale=alt.Scale(domain=list(names.values()), range=["#86b6ef", "#1c5cab"]),
            legend=alt.Legend(orient="top"),
        ),
        opacity=alt.condition(alt.datum.series == "Daily mean", alt.value(0.55), alt.value(1)),
        strokeWidth=alt.condition(alt.datum.series == "Daily mean", alt.value(1), alt.value(2.5)),
        tooltip=["ist_date:T", "series:N", alt.Tooltip("value:Q", format=".1f")],
    )
)
st.altair_chart(pm2_5_chart, width="stretch")
st.caption("The average covers that day and the 29 before it, even before the first chosen date.")

for column, title, unit, draw in [
    ("temperature_mean_c", "Mean temperature", "°C", st.line_chart),
    ("precipitation_total_mm", "Rainfall", "mm", st.bar_chart),
]:
    st.subheader(f"{title}, daily ({unit})")
    draw(daily, x="ist_date", y=column, x_label="Date (IST)", y_label=unit)
with st.expander("Daily numbers"):
    st.dataframe(daily, hide_index=True)
