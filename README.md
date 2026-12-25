# Retail Data Lakehouse + BI Layer

**Status:** MVP built and running (Day 1, 25 Dec 2026). Synthetic data.

A Bronze → Silver → Gold data pipeline over retail transactions, with
data-quality checks, a SQLite warehouse, Gold KPI tables and an HTML dashboard.

## Architecture
```
generate_bronze()  -> data/bronze_orders.csv   (raw, intentionally messy)
to_silver()        -> data/silver_orders.csv   (deduped, nulls/invalid removed, revenue computed)
to_gold()          -> output/gold_*.csv + output/warehouse.db (SQLite)
quality_report()   -> output/data_quality_report.md
dashboard()        -> output/dashboard.html
```

## Run it
```bash
pip install pandas pytest
python src/pipeline.py
pytest -q
open output/dashboard.html
```

## Design decisions
- Messiness is injected on purpose (null regions, duplicate orders, negative
  quantities) so Silver cleaning and quality checks do real, verifiable work.
- Revenue = quantity × unit_price × (1 − discount), computed once in Silver so
  every Gold table agrees (a test asserts Gold totals match Silver).
- SQLite now for portability; schema is plain SQL tables, ready to move to
  PostgreSQL/DuckDB, then dbt models + Airflow scheduling.

## Roadmap
- [x] Bronze/Silver/Gold pipeline + quality checks + dashboard + tests
- [ ] Real public dataset instead of synthetic
- [ ] dbt transformations, Airflow schedule, Docker, GitHub Actions CI
- [ ] Power BI dashboard on Gold tables; architecture diagram; demo video

## Honesty note
Scaffolded with AI assistance; built and explained incrementally by visma rai.
Results/screenshots are added only as they are actually produced.
