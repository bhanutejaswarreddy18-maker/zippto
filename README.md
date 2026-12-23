# Zippto Night Owl — End-to-End Business Analytics

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit%20%2B%20Plotly-FF4B4B.svg)](https://streamlit.io/)
[![SQL](https://img.shields.io/badge/SQL-SQLite%20Cross--Verified-0F766E.svg)]()

End-to-end profitability, customer habit, operations SLA, and A/B experiment analytics for **Zippto Night Owl** — Zippto's midnight-to-4 AM grocery delivery launch across **Bengaluru, Mumbai, Gurugram, and Hyderabad**.

> **Executive Verdict: DO NOT STOP Night Owl — OPTIMIZE & RESTRUCTURE IT.**  
> End blanket free night delivery (whose lift decayed from **+36.57% in W9 to -0.03% in W16**) and consolidate **Gurugram & Hyderabad** from 4 → 2 night-enabled dark stores. This turns Night Owl from **-₹6.32 L / 8 weeks** into a **profitable growth channel** while retaining **85.72% repeat night-customer habit**.

---

## Key Highlights at a Glance

| Metric | Value | Key Insight |
|---|---|---|
| **Cleaned Delivered Orders (16W)** | `316,981` | Down from `340,249` raw rows (`3,702` duplicates, `900` test orders removed) |
| **Night Order Share (W9–W16)** | `16.89%` | `29,343` of `173,726` post-launch orders |
| **Night vs Day AOV** | `₹475.08` vs `₹575.30` | Night baskets are ₹100.22 (-17.4%) smaller |
| **Night vs Day Contribution Margin** | `₹-21.52` vs `₹97.17` | Night is **variable-margin positive (+₹48.71/order)**; fixed store cost drives loss |
| **Worst Night City** | `Hyderabad` (`-₹52.14/ord`) | Gurugram & Hyderabad drive **83.8%** of total Night Owl loss |
| **Night Repeat Rate** | `85.72%` | `7,687` of `8,968` night buyers ordered 2+ times (avg 3.27 orders/buyer) |
| **On-Time Delivery %** | `80.31%` Night vs `66.58%` Day | **SLA Illusion:** Night promises `15 min` vs `10 min` Day (actual: `12.51m` vs `9.12m`) |
| **Refund Rate (% of GMV)** | `2.72%` Night vs `1.81%` Day | 1.50× higher at night (parent-linked, correcting +6h refund lag) |
| **Experiment Lift (Free Delivery)** | `+14.85%` (8W avg) | `0.7467` vs `0.6501` night orders/user — **collapsed to -0.03% by Week 16** |

---

## Visual Summary

![Night Order Unit Economics Bridge](reports/figures/03_unit_economics_bridge.png)
![City Night CM and Break-Even](reports/figures/02_city_night_economics.png)
![Experiment Novelty Decay](reports/figures/04_experiment_novelty_decay.png)

---

## Complete Answers to All 12 Business Questions

Full table with exact SQLite SQL queries is available in [`reports/business_questions_answers.csv`](reports/business_questions_answers.csv) and [`sql/02_business_questions.sql`](sql/02_business_questions.sql).

1. **Total delivered orders (16 weeks, cleaned):** `316,981`
2. **Net GMV by city since launch (ranked):** `1. Bengaluru: ₹32,123,771.74` | `2. Mumbai: ₹29,164,027.49` | `3. Gurugram: ₹17,017,372.66` | `4. Hyderabad: ₹16,815,852.52`
3. **Night order share since launch:** `16.89%` (`29,343` / `173,726`)
4. **Average GMV (Night vs Day):** Night `₹475.08` | Day `₹575.30`
5. **On-time delivery % (Night vs Day):** Night `80.31%` (15-min SLA) | Day `66.58%` (10-min SLA)
6. **Contribution margin per order (Night vs Day):** Night `₹-21.52` | Day `₹97.17`
7. **Most negative CM/night order city:** `Hyderabad` (`₹-52.14/order`; Gurugram close second at `₹-50.65/order`)
8. **Night repeat rate:** `85.72%` (`7,687` of `8,968` customers)
9. **Refund rate (% of GMV):** Night `2.72%` | Day `1.81%`
10. **Duplicate order rows removed:** `3,702` (`1,133` exact + `2,569` cross-format city/UTC-IST duplicates)
11. **Raw rows with UTC timestamps:** `102,224` (`30.04%` of raw rows — 100% of `legacy_pos`)
12. **Free-delivery vs Control experiment:** `0.7467` vs `0.6501` night orders per assigned user (`+14.85%` lift, p = `1.66e-10`; decayed to `-0.03%` by W16)

---

## Project Structure

```
zippto-night-owl-analysis/
├── data/
│   ├── raw/                        # Original v1.1 dataset (gitignored)
│   └── processed/                  # Cleaned Parquet & SQLite DB (generated, gitignored)
├── src/
│   ├── config.py                   # Paths, launch boundaries, city map, cost loaders
│   ├── clean_data.py               # Reproducible cleaning pipeline + audit JSON
│   ├── database.py                 # SQLite loader & query helper
│   ├── analysis.py                 # All 12 business questions (Python + SQL parity)
│   ├── unit_economics.py           # CM bridge, store-night allocation, break-even
│   ├── experiment.py               # SRM, balance, Welch t-test, MWU, novelty decay
│   ├── bonus.py                    # Halo/cannibalization, Holt-Winters forecast, chatbot
│   ├── run_pipeline.py             # Master end-to-end runner
│   └── generate_reports.py         # Matplotlib/Seaborn figures + ReportLab PDFs
├── sql/
│   ├── 01_data_cleaning_audit.sql
│   ├── 02_business_questions.sql
│   ├── 03_unit_economics.sql
│   └── 04_experiment_analysis.sql
├── notebooks/
│   ├── 01_data_cleaning_and_eda.ipynb
│   ├── 02_kpis_unit_economics_and_experiment.ipynb
│   └── 03_bonus_analysis_and_forecast.ipynb
├── dashboard/
│   └── app.py                      # Interactive Streamlit + Plotly dashboard
├── reports/
│   ├── figures/                    # 6 publication-ready PNG figures
│   ├── data_cleaning_audit.json
│   ├── business_questions_answers.csv
│   ├── analysis_summary.json
│   ├── Zippto_Night_Owl_CFO_Memo.pdf       # One-page CFO decision memo
│   └── Zippto_Night_Owl_Final_Report.pdf   # Full analytics report
├── tests/
│   └── test_pipeline.py            # Automated integrity & SQL-parity tests
├── requirements.txt
└── .gitignore
```

---

## Quickstart & Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Place raw dataset files** in `data/raw/` (from `zippto_night_owl_v1.1.zip`).
3. **Run the complete analytics pipeline (cleaning + SQLite + all 12 SQL checks + stats + forecast):**
   ```bash
   python src/run_pipeline.py
   ```
4. **Generate figures & PDF reports (CFO Memo + Final Report):**
   ```bash
   python src/generate_reports.py
   ```
5. **Run automated validation tests:**
   ```bash
   pytest tests/test_pipeline.py
   ```
6. **Launch the interactive Streamlit dashboard:**
   ```bash
   streamlit run dashboard/app.py
   ```

---

## AI Judgment & Human Validation

- **Where AI helped:** Accelerated scaffolding for the modular Python pipeline, SQL verification harness, Plotly/Streamlit dashboard, ReportLab PDF layouts, and statistical tests.
- **How outputs were verified:** Every single one of the 12 business questions is asserted to match between Pandas and standalone SQLite SQL (`tests/test_pipeline.py`).
- **Actual observed AI error & correction:** Before executing the pipeline, an initial draft of `src/analysis.py` included placeholder prose assuming night on-time SLA would trail day SLA and night repeat rate would be ~40%. Running the real pipeline immediately disproved both (**80.31% vs 66.58%** on-time %, and **85.72%** repeat rate). Investigating *why* revealed that night uses a 15-min SLA vs 10-min day (actual delivery is slower: 12.51 min vs 9.12 min). All interpretations were rewritten strictly from verified data.
- **Critical data traps caught via human-guided forensics:**
  - Naive `drop_duplicates()` catches only `1,133` exact rows, missing `2,569` cross-format city/UTC-IST duplicates (true total: `3,702`).
  - Refund rows carry a fixed **+6-hour timestamp lag**; naive grouping misclassifies `2,946` evening refunds as night (true count: `1,357`).

---

## License

Portfolio & educational analytics project built on the Zippto Night Owl v1.1 dataset.
