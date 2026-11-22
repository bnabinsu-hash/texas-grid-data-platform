.PHONY: install ingest backfill build test dagster dashboard charts docs all clean

export BRONZE_PATH := $(CURDIR)/data/bronze
export WAREHOUSE_PATH := $(CURDIR)/data/warehouse/grid.duckdb

install:
	pip install -r requirements.txt

ingest:            ## incremental load into bronze (needs EIA_API_KEY)
	python -m ingest.run

backfill:          ## e.g. make backfill START=2021-02-01 END=2021-02-28
	python -m ingest.run --start $(START) --end $(END)

build:             ## dbt: silver + gold models and all data tests
	mkdir -p data/warehouse
	cd transform && dbt build

test:
	cd transform && dbt parse --quiet
	python -m pytest -q

dagster:           ## Dagster UI at http://localhost:3000
	cd transform && dbt parse --quiet
	dagster dev -m orchestration.definitions

dashboard:
	streamlit run dashboard/app.py

charts:
	python -m analysis.make_charts

docs:              ## dbt docs site at http://localhost:8080
	cd transform && dbt docs generate && dbt docs serve

all: test build charts

clean:
	rm -rf data/warehouse transform/target transform/logs
