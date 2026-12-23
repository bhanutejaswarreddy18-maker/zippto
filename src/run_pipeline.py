"""Master runner executing cleaning, SQLite build, KPI validation, and all analyses."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.clean_data import run_cleaning_pipeline
from src.database import build_sqlite_database
from src.analysis import compute_all_business_questions
from src.unit_economics import run_unit_economics
from src.experiment import run_experiment_analysis
from src.bonus import run_bonus_analysis
from src.config import REPORTS_DIR


def main() -> None:
    print("[1/6] Running reproducible data cleaning pipeline...")
    audit = run_cleaning_pipeline(save_outputs=True)
    print(f"      Cleaned delivered orders (16w): {audit['cleaned_row_counts']['delivered_orders_all_16_weeks']:,}")

    print("[2/6] Building SQLite database for SQL cross-verification...")
    build_sqlite_database()

    print("[3/6] Computing & SQL-cross-checking all 12 business questions...")
    answers_df, q_details = compute_all_business_questions()
    print("      All 12 Python vs SQL assertions PASSED!")

    print("[4/6] Running unit economics & break-even analysis...")
    ue = run_unit_economics()

    print("[5/6] Running statistical experiment analysis...")
    exp = run_experiment_analysis()

    print("[6/6] Running bonus analyses (halo effect & 4-week forecast)...")
    bonus = run_bonus_analysis()

    summary = {
        "audit": audit,
        "questions": q_details,
        "unit_economics": ue,
        "experiment": exp,
        "bonus": bonus,
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = REPORTS_DIR / "analysis_summary.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)

    print(f"\nSaved full analysis summary to: {out_path}")
    print("\n=== ALL 12 BUSINESS QUESTION ANSWERS ===")
    for r in answers_df.itertuples():
        print(f"Q{r.question_no:02d}. {r.business_question}")
        print(f"     -> {r.actual_answer}")


if __name__ == "__main__":
    main()
