import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pipeline import generate_bronze, to_silver, to_gold

def test_silver_is_clean():
    silver, stats = to_silver(generate_bronze(500))
    assert silver["order_id"].is_unique
    assert silver["region"].notna().all()
    assert (silver["quantity"] > 0).all()
    assert stats["silver_rows"] < stats["bronze_rows"]  # messy rows were removed

def test_gold_revenue_matches_silver():
    silver, _ = to_silver(generate_bronze(500))
    monthly, by_cat, by_region, _ = to_gold(silver)
    assert abs(monthly["revenue"].sum() - silver["revenue"].sum()) < 1.0
    assert abs(by_cat["revenue"].sum() - silver["revenue"].sum()) < 1.0
