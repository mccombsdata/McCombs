# Fixing the Fizz — Walmart DSD Decision Lab V5

A Streamlit BI dashboard for the deidentified/perturbed **McCombs Fixing the Fizz** academic case. Built on V4: the red-to-blue Tableau-style availability and FTPR charts, store × brand heatmap, comparisons, operations, and data quality views are preserved.

## What's new in V5

1. **Complete sortable brand leaderboard:** all brands in the current filter (57 in the full provided file); recorded sales, unweighted and forecast-demand-weighted in-stock, coverage, reported FTPR and its coverage, gap to target, store count, product count, and modeled scenario dollars. Sort by clicking column headers, pick ranking order, or click a row for brand/store drilldowns.
2. **Product × store × sampled-date revenue scenario:** 

   `forecast_units * max(0, (target_instock_pct - observed_instock_pct) / 100) * estimated_unit_price * assumed_recovery_fraction`

   Estimated price = positive historical recorded sales divided by positive historical units for that store-item, falling back to an item-level price when necessary. Rows with missing or invalid availability, demand, or price are **excluded from modeled dollars**; coverage is reported. The default target is 95%, *not a confirmed Walmart objective*. The model is not an observed lost-sales calculation; forecast is an imperfect demand proxy and recovery is an assumption.
3. **Recovery simulator:** adjustable target (sidebar), base recovery (sidebar), conservative and optimistic recoveries (Revenue simulator tab); three scenarios and brand-level dollar contributions; coverage and model caveats.
4. **Ranked Pareto opportunities:** brand/store/product or aggregates; interactive row selection and CSV export; top-10 concentration and top-25 Pareto with cumulative share.
5. **Diagnostic drilldown:** choose a ranked store/product and see sampled-date inventory/in-stock trends, on-hand/pipeline/on-order/in-transit/in-warehouse summaries, carry and replenishment status, simulated delivery schedule/time and merchandiser minutes, and same-window store-item FTPR where applicable. Observational, **not causal**.

## Deploy over your existing V4 app (no new website necessary)

1. Download and unzip the V5 archive.
2. In your **existing GitHub repository**, replace the root `app.py`, `analysis.py`, `visuals.py`, `requirements.txt`, and `README.md` with the V5 versions.
3. **Add two new required files** to the repository root: `opportunity.py` and `v5_views.py`.
4. Optionally update `.streamlit/config.toml`, and commit. Streamlit Community Cloud will redeploy the connected app at the same URL.
5. Open the site and upload **both original CSVs**, as before. Do not upload these CSVs to GitHub.

Top-level application files should be:

```
app.py
analysis.py
visuals.py
opportunity.py        # NEW
v5_views.py           # NEW
requirements.txt
README.md
.gitignore
.streamlit/config.toml
```

Optional automated test: `python -m unittest discover -s tests` after installing the requirements. The tests use tiny synthetic data; your original datasets are not bundled.

## Important methodology and disclosure

- **Sampled dates:** Source sales observations cover 52 sampled dates, **not** all 365 daily observations. Dollar scenario totals apply **only to observed sampled rows**. There is no annual extrapolation.
- **Unit price:** Weighted transaction proxy from `sales_amt / unit_qty` restricted to positive sales and unit rows; use store-item history first, item-wide fallback second. It is not a margin or realized future selling price.
- **Scenario opportunity:** Target-in-stock gap is calculated on **each row**, not from a brand-average gap, so a brand with an average above 95% may still have at-risk individual items. Zero-gap rows contribute $0 to the modeled *increment*, which does not imply $0 sales or $0 total lost sales.
- **Recovery:** Adjustable assumed fraction of modeled demand opportunity captured as incremental purchases. Accounts for substitution/conversion only by assumption; not estimated from a causal experiment.
- **Forecast quality:** `fcst_dmand_each_qty` needs business-definition validation. Using it as full-availability demand can be biased. Observed 0% in-stock rows may simultaneously show positive sales; these discrepancies are flagged.
- **Availability missingness:** Missing values and CSD Singles' all-missing availability are not treated as 0% and cannot be assigned opportunity dollars under this formula. Data availability and model eligibility are displayed.
- **FTPR:** Uses its ~six-week window and is aggregated **before** joining to brand tables, avoiding duplicating rate records across weekly rows. Reported rates may not reconcile with counts due to perturbation.
- **Operational diagnosis:** Delivery patterns and merchandising time are **synthetic**; delivery schedule and time fields are strings (e.g. `Tue,Fri`, `08:15`). The app presents clues, not causal attribution.
- **All case sales and inventory figures are deidentified/perturbed and must not be represented as actual Walmart financial results.**

## Privacy

- Source CSVs are **not included** in this package or embedded in GitHub code.
- Manual file uploads remain required each new Streamlit session; no persistent data database is configured.
- Session-scoped `st.cache_data(scope="session")` is used for parsed CSVs, not global shared data caches. Uploads still travel to and are processed on the **Streamlit host**. Confirm third-party cloud processing approval with your sponsor, restrict app/repository access, and handle exports securely.

## Local launch (optional)

```bash
python3 -m pip install -r requirements.txt
python3 -m streamlit run app.py
```
