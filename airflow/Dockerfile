FROM apache/airflow:slim-3.4.1-python3.12

# The pipeline gets its own virtual environment, because dbt and Airflow need different
# versions of the same libraries.
USER root
RUN mkdir -p /opt/pipeline /opt/airflow/state/data && chown -R airflow:0 /opt/pipeline /opt/airflow/state
USER airflow
WORKDIR /opt/pipeline
COPY --chown=airflow:0 requirements.txt .
RUN python -m venv venv \
    && venv/bin/pip install --no-cache-dir --require-hashes -r requirements.txt
COPY --chown=airflow:0 src src
COPY --chown=airflow:0 dbt dbt
COPY --chown=airflow:0 airflow/dags /opt/airflow/dags

# One machine, one user, for learning and replay. Not a production Airflow.
ENV AIRFLOW__CORE__EXECUTOR=LocalExecutor \
    AIRFLOW__CORE__LOAD_EXAMPLES=False \
    AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_ALL_ADMINS=True \
    AIRFLOW__DATABASE__SQL_ALCHEMY_CONN=sqlite:////opt/airflow/state/airflow.db \
    AIRFLOW__LOGGING__BASE_LOG_FOLDER=/opt/airflow/state/logs
WORKDIR /opt/airflow
CMD ["standalone"]
