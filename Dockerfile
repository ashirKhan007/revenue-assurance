FROM python:3.12-slim

WORKDIR /app
RUN useradd --create-home --uid 1000 app && mkdir data && chown app data
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY --chown=app src src
COPY --chown=app dbt dbt
COPY --chown=app .streamlit .streamlit
RUN chown app dbt

ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1
USER app
ENTRYPOINT ["python", "-m", "revenue_assurance"]
CMD ["run"]
