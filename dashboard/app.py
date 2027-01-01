"""Bengaluru weather and air quality dashboard. Reads the Parquet export only."""

import os
from pathlib import Path

import queries
import streamlit as st

DEFAULT = Path(__file__).parent.parent / "data" / "export" / "daily_summary.parquet"
PATH = Path(os.environ.get("PARQUET_PATH", DEFAULT))

st.set_page_config(page_title="Bengaluru weather and air quality", layout="wide")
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

st.header("Daily trends")
daily = queries.daily(PATH, start, end)
for column, title, unit, draw in [
    ("pm2_5_mean_ugm3", "Mean PM2.5", "µg/m³", st.line_chart),
    ("temperature_mean_c", "Mean temperature", "°C", st.line_chart),
    ("precipitation_total_mm", "Rainfall", "mm", st.bar_chart),
]:
    st.subheader(f"{title}, daily ({unit})")
    draw(daily, x="ist_date", y=column, x_label="Date (IST)", y_label=unit)
with st.expander("Daily numbers"):
    st.dataframe(daily, hide_index=True)

st.header("Monthly patterns")
st.caption("Each bar averages every chosen day in that calendar month, across years.")
monthly = queries.monthly(PATH, start, end)
for column, title, unit in [
    ("pm2_5_mean_ugm3", "Mean PM2.5", "µg/m³"),
    ("temperature_mean_c", "Mean temperature", "°C"),
    ("rain_mm_per_day", "Rainfall per day", "mm"),
]:
    st.subheader(f"{title} by month ({unit})")
    st.bar_chart(monthly, x="month", y=column, x_label="Month", y_label=unit)
with st.expander("Monthly numbers"):
    st.dataframe(monthly, hide_index=True)
