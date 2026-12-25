"""Retail Data Lakehouse MVP: Bronze -> Silver -> Gold.

Bronze: raw (synthetic, intentionally messy) retail transactions as landed.
Silver: cleaned, typed, deduplicated transactions.
Gold:   business-ready KPI tables (monthly revenue, category, region, RFM-ish customers).
Storage: CSV layers + SQLite warehouse (portable; swap for PostgreSQL/DuckDB later).
"""
import random, sqlite3
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT = ROOT / "data", ROOT / "output"

CATEGORIES = {"Electronics": (4999, 89999), "Fashion": (499, 7999),
              "Groceries": (99, 2499), "Home": (299, 19999), "Sports": (399, 12999)}
REGIONS = ["Bengaluru", "Mumbai", "Delhi", "Chennai", "Hyderabad", "Pune"]

def generate_bronze(n=5000, seed=42):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        cat = rng.choice(list(CATEGORIES)); lo, hi = CATEGORIES[cat]
        rows.append({
            "order_id": f"ORD-{100000+i}", "customer_id": f"CUST-{rng.randint(1,800):04d}",
            "order_date": f"2026-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}",
            "region": rng.choice(REGIONS), "category": cat,
            "quantity": rng.randint(1, 5), "unit_price": round(rng.uniform(lo, hi), 2),
            "discount_pct": rng.choice([0, 0, 5, 10, 15, 20]),
        })
    df = pd.DataFrame(rows)
    # Intentional messiness so Silver cleaning is real work:
    df.loc[df.sample(40, random_state=1).index, "region"] = None          # nulls
    df = pd.concat([df, df.sample(60, random_state=2)], ignore_index=True)  # duplicates
    df.loc[df.sample(25, random_state=3).index, "quantity"] = -1          # invalid qty
    DATA.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA / "bronze_orders.csv", index=False)
    return df

def to_silver(bronze):
    df = bronze.copy()
    before = len(df)
    df = df.drop_duplicates(subset="order_id")
    df = df.dropna(subset=["region"])
    df = df[df["quantity"] > 0]
    df["order_date"] = pd.to_datetime(df["order_date"])
    df["revenue"] = (df["quantity"] * df["unit_price"] * (1 - df["discount_pct"]/100)).round(2)
    df = df.sort_values("order_date").reset_index(drop=True)
    df.to_csv(DATA / "silver_orders.csv", index=False)
    return df, {"bronze_rows": before, "silver_rows": len(df), "rows_removed": before-len(df)}

def to_gold(silver):
    monthly = (silver.assign(month=silver["order_date"].dt.to_period("M").astype(str))
               .groupby("month").agg(orders=("order_id","count"), revenue=("revenue","sum")).reset_index())
    by_cat = (silver.groupby("category").agg(orders=("order_id","count"), revenue=("revenue","sum"),
              avg_order_value=("revenue","mean")).round(2).reset_index().sort_values("revenue", ascending=False))
    by_region = (silver.groupby("region").agg(orders=("order_id","count"), revenue=("revenue","sum"))
                 .reset_index().sort_values("revenue", ascending=False))
    customers = (silver.groupby("customer_id").agg(orders=("order_id","count"), total_spent=("revenue","sum"),
                 last_order=("order_date","max")).reset_index().sort_values("total_spent", ascending=False))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, frame in [("gold_monthly_revenue", monthly), ("gold_category_kpis", by_cat),
                        ("gold_region_kpis", by_region), ("gold_top_customers", customers.head(50))]:
        frame.to_csv(OUT / f"{name}.csv", index=False)
    with sqlite3.connect(OUT / "warehouse.db") as con:
        silver.to_sql("silver_orders", con, if_exists="replace", index=False)
        monthly.to_sql("gold_monthly_revenue", con, if_exists="replace", index=False)
        by_cat.to_sql("gold_category_kpis", con, if_exists="replace", index=False)
        by_region.to_sql("gold_region_kpis", con, if_exists="replace", index=False)
    return monthly, by_cat, by_region, customers

def quality_report(silver, stats):
    checks = {
        "no_duplicate_order_ids": int(silver["order_id"].duplicated().sum()) == 0,
        "no_null_regions": int(silver["region"].isna().sum()) == 0,
        "all_quantities_positive": bool((silver["quantity"] > 0).all()),
        "all_revenue_positive": bool((silver["revenue"] > 0).all()),
    }
    lines = ["# Data Quality Report", "", f"- Bronze rows: {stats['bronze_rows']}",
             f"- Silver rows: {stats['silver_rows']}", f"- Rows removed in cleaning: {stats['rows_removed']}", ""]
    lines += [f"- {'PASS' if ok else 'FAIL'}: {name}" for name, ok in checks.items()]
    (OUT / "data_quality_report.md").write_text("\n".join(lines) + "\n")
    return checks

def dashboard(monthly, by_cat, by_region, silver):
    def bars(frame, label, value):
        mx = frame[value].max()
        return "".join(f"<div class='row'><span>{r[label]}</span><div class='bar' style='width:{r[value]/mx*100:.0f}%'></div><b>₹{r[value]:,.0f}</b></div>"
                       for _, r in frame.iterrows())
    html = f"""<!doctype html><meta charset='utf-8'><title>Retail Lakehouse Dashboard</title>
<style>body{{font-family:system-ui;margin:40px;color:#111}} .row{{display:flex;gap:12px;align-items:center;margin:6px 0}}
.row span{{width:110px}} .bar{{height:18px;background:#2563eb;border-radius:4px;min-width:4px}} .kpis{{display:flex;gap:24px}}
.kpi{{background:#f3f4f6;padding:16px;border-radius:12px}}</style>
<h1>Retail Data Lakehouse — Gold Layer Dashboard</h1>
<div class='kpis'><div class='kpi'><h2>₹{silver['revenue'].sum():,.0f}</h2>Total revenue</div>
<div class='kpi'><h2>{len(silver):,}</h2>Clean orders</div>
<div class='kpi'><h2>₹{silver['revenue'].mean():,.0f}</h2>Avg order value</div></div>
<h2>Revenue by category</h2>{bars(by_cat,'category','revenue')}
<h2>Revenue by region</h2>{bars(by_region,'region','revenue')}
<h2>Monthly revenue</h2>{bars(monthly,'month','revenue')}
<p>Synthetic data. Pipeline: Bronze → Silver → Gold (see README).</p>"""
    (OUT / "dashboard.html").write_text(html)

if __name__ == "__main__":
    bronze = generate_bronze()
    silver, stats = to_silver(bronze)
    monthly, by_cat, by_region, _ = to_gold(silver)
    checks = quality_report(silver, stats)
    dashboard(monthly, by_cat, by_region, silver)
    print(stats); print("quality:", checks)
    print(f"total_revenue=₹{silver['revenue'].sum():,.2f} orders={len(silver)}")
    print("top category:", by_cat.iloc[0]["category"], "| top region:", by_region.iloc[0]["region"])
