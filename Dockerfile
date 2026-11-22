FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    DAGSTER_HOME=/app/.dagster_home \
    BRONZE_PATH=/app/data/bronze \
    WAREHOUSE_PATH=/app/data/warehouse/grid.duckdb

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# build the dbt manifest at image build time so Dagster can load the dbt assets
RUN mkdir -p "$DAGSTER_HOME" /app/data/warehouse \
 && cd transform && dbt parse --quiet

EXPOSE 3000 8501
CMD ["dagster", "dev", "-h", "0.0.0.0", "-p", "3000", "-m", "orchestration.definitions"]
