"""V6: explicit sampled-Thursday annualization and observed-sales benchmarks.

Inputs are perturbed, sampled DAILY snapshots, not full-week totals.  None
of these modeled values are observed lost sales or audited financial totals.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

# Dates in the sample when Walmart stores were closed. These observations stay
# in raw exports, but do not represent a normal trading Thursday.
CLOSED_DATES = frozenset({'2025-11-27', '2025-12-25'})
OPEN_DAYS_IN_SAMPLE_YEAR = 363  # 365 calendar days less those two closures


def sample_calendar_info(daily: pd.DataFrame):
    """Count *global* observation dates; must pass the unfiltered full dataset."""
    dates = pd.DatetimeIndex(pd.to_datetime(daily['date'].dropna().unique())).normalize()
    dates = dates.sort_values()
    holiday = pd.to_datetime(list(CLOSED_DATES))
    n_open = int((~dates.isin(holiday)).sum())
    n_closed = int(dates.isin(holiday).sum())
    weekdays = sorted(set(dates.day_name()))
    complete = (len(dates) == 52 and n_open == 50 and n_closed == 2 and
                weekdays == ['Thursday'] and (dates.max() - dates.min()).days == 357)
    # This ratio is a transparent open-Thursday-to-open-calendar-day heuristic.
    return {'dates':len(dates), 'open_sample_dates':n_open,
            'closed_sample_dates':n_closed, 'weekdays':weekdays,
            'complete_sample':complete,
            'annual_factor':OPEN_DAYS_IN_SAMPLE_YEAR / n_open if complete else np.nan}


def healthy_sales_benchmark(daily: pd.DataFrame, target: float=95, min_healthy: int=8):
    """Observed daily-sales counterfactual from high-availability same-store/item days.

    Benchmark = mean/median sales_amt when availability >= target at the same
    store/item, using only nonholiday, valid sales, valid availability.

    For below-target dates, the observed difference from its reference is
    scaled to the selected target using (target-A)/(healthy_mean_availability-A),
    capped at [0,1]. Negative days are retained until the *store/item group*
    level, where net negatives are clipped to 0. This is NOT a causal model:
    seasonality, promotions, prices and stockout-endogeneity remain unadjusted.

    Excludes implausible observations with positive sales at recorded 0% in-stock.
    Returns sample-day group-level net opportunity and audit diagnostics.
    """
    cols=['date','store_id','item_id','brand','category_desc','sales_amt','instock_pct']
    d=daily[cols].copy()
    d['date']=pd.to_datetime(d['date'])
    d=d.loc[~d['date'].dt.strftime('%Y-%m-%d').isin(CLOSED_DATES)]
    d['valid_record']=d['sales_amt'].ge(0) & d['instock_pct'].between(0,100)
    d['inconsistent_zero'] = d['valid_record'] & d['instock_pct'].eq(0) & d['sales_amt'].gt(0)
    d=d.loc[d['valid_record'] & ~d['inconsistent_zero']].copy()
    keys=['store_id','item_id']
    good=d.loc[d['instock_pct'].ge(target)]
    reference=good.groupby(keys,observed=True).agg(
        healthy_obs=('sales_amt','size'),
        healthy_mean_sales=('sales_amt','mean'),
        healthy_median_sales=('sales_amt','median'),
        healthy_mean_availability=('instock_pct','mean')
    ).reset_index()
    d=d.loc[d['instock_pct'].lt(target)].merge(reference,on=keys,how='left',validate='many_to_one')
    eligible=d['healthy_obs'].ge(min_healthy) & d['healthy_mean_availability'].gt(d['instock_pct'])
    d['is_modeled']=eligible
    # Safe division, scalar selected target vs actual healthy mean rate, return 0 if invalid.
    denom=(d['healthy_mean_availability'] - d['instock_pct']).where(eligible)
    adjustment=((float(target) - d['instock_pct']) / denom).clip(0,1).fillna(0)
    d['gap_weight']=adjustment
    d['mean_gap_day']=np.where(eligible,(d['healthy_mean_sales']-d['sales_amt'])*adjustment,0.0)
    d['median_gap_day']=np.where(eligible,(d['healthy_median_sales']-d['sales_amt'])*adjustment,0.0)
    grouped=d.groupby(['brand','category_desc','store_id','item_id'],observed=True).agg(
        low_avail_obs=('sales_amt','size'),
        model_ready_obs=('is_modeled','sum'),
        daily_sales_on_low_dates=('sales_amt','sum'),
        mean_net_gap=('mean_gap_day','sum'),
        median_net_gap=('median_gap_day','sum')
    ).reset_index()
    grouped['mean_sample_opportunity']=grouped['mean_net_gap'].clip(lower=0)
    grouped['median_sample_opportunity']=grouped['median_net_gap'].clip(lower=0)
    checks={
        'nonholiday_source_rows':int((~pd.to_datetime(daily['date']).dt.strftime('%Y-%m-%d').isin(CLOSED_DATES)).sum()),
        'valid_below_target_rows':int(len(d)),
        'benchmarked_below_target_rows':int(eligible.sum()),
        'eligible_store_items':int((grouped['model_ready_obs']>0).sum()) if len(grouped) else 0,
        'low_availability_store_items':int(len(grouped)),
        'excluded_zero_positive':int((daily['instock_pct'].eq(0) & daily['sales_amt'].gt(0) &
                 ~pd.to_datetime(daily['date']).dt.strftime('%Y-%m-%d').isin(CLOSED_DATES)).sum()),
        'mean_net_total_pre_floor':float(d['mean_gap_day'].sum()),
        'median_net_total_pre_floor':float(d['median_gap_day'].sum()),
    }
    return grouped,checks
