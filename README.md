# Fixing the Fizz — V6 | Sampled-Thursday annualization

**V6 adds a more transparent scale-of-business view and a separately labeled actual-sales benchmark, while retaining the V5 dashboard features.** The two Walmart case CSVs are still uploaded manually each session. The ZIP contains no case data.

## Upgrade the existing Streamlit/GitHub app

Unzip and replace the files in the **root of your existing GitHub repository** (not the ZIP itself). Keep `app.py`, `analysis.py`, `visuals.py`, `opportunity.py`, `v5_views.py`, `requirements.txt`, `.streamlit/config.toml`, and `.gitignore`. **Add `annual_model.py` and `v6_views.py`.** Optionally add `tests/` and update this README. Commit the changes to the branch Streamlit deploys. You do **not** need a new Streamlit app or link. Upload your two CSVs in the app sidebar after redeployment.

## Changes

1. **Annualized KPI** at the top, alongside the unmodified recorded-Thursday sales. The annualized estimate is disabled when the global date range is shortened.
2. **V6 Annualized impact** tab opens first. Calculates an illustrative annual estimate using 50 open Thursday observations and 363 assumed annual trading days, a **7.26×** multiplier (not 7×). Thanksgiving, Nov. 27, 2025, and Christmas, Dec. 25, 2025, remain in observed sales but are excluded from normal-day extrapolation.
3. **Historical healthy-inventory benchmark**: at each store × item, compare sales on below-target in-stock days to its own sales on at least 8 days with availability >= target. Choose the historical median or mean as reference and adjust the gap toward the selected target availability. Positive and negative differences net within each store-item before flooring positive net gaps. Model excludes closure dates, missing or invalid sales / availability, and contradictory 0%-in-stock with positive-sales observations. This is descriptive **not causal** and **not verified lost revenue**.
4. **Side-by-side forecast-demand scenario**: the V5 model is still available, and now excludes the two closure Thursdays from its opportunity calculations. Its forecast-base opportunity is *not* the same metric as historical observed-sales gaps. Both modeled scenarios can be annualized under the same clearly stated 7.26× assumption.
5. **Annualized brand and store rankings**, CSV export of the underlying store-product audit, and transparent coverage and recovery assumptions. Existing all-brand leaderboard, heatmap, Pareto, inventory diagnostics, FTPR analysis, and manual uploading remain.

## Interpretation and caveats

- All Thursday observations are **assumed** to be individual trading-day sales snapshots based on holiday evidence; Walmart's data dictionary/client should confirm the grain before final reporting.
- The 50-to-363 conversion is a deliberately simple **extrapolation**, not actual audited annual sales. Thursday may differ from Monday/weekend sales; demand is seasonal, observations can be missing, and case figures are perturbed/deidentified.
- The healthy-days model is **not a confidence interval**; mean- and median-based results are alternative benchmarks. Promotions, demand spikes causing stockouts, and assortment churn can bias comparisons. The method nets losses and gains per store-item before treating only positive net gaps as potential opportunity. This conditional positive-shortfall method can still substantially overstate any causal loss.
- **Do not multiply availability, FTPR or nil-pick percentages by 7.26.** They are rates. Sampled sales and modeled scenario *dollars* have different meanings and are never labeled interchangeable.
- The 95% scenario target is exploratory, not a Walmart-approved operational standard. A scenario's recovery percentage is an assumed, not measured, conversion rate.
- The six-week FTPR dataset is not annualized. Its rates are observed-window summaries.
- Both dashboards still process uploaded data in your Streamlit host, even with a public or private GitHub repository. Get appropriate data-sharing approval and restrict access.

## Optional tests and local use

```bash
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests
python3 -m streamlit run app.py
```
