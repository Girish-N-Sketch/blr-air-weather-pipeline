FROM apache/airflow:3.4.1-python3.12

# The pipeline gets its own virtual environment so dbt cannot clash with Airflow.
COPY requirements-pipeline.txt /tmp/requirements-pipeline.txt
RUN python -m venv /home/airflow/pipeline-venv \
    && /home/airflow/pipeline-venv/bin/pip install --no-cache-dir -r /tmp/requirements-pipeline.txt
