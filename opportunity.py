"""V5 revenue opportunity *scenario*, not observed lost sales.

All calculations start from an item x store x sampled date observation.

A 95% target scenario is:
  forecast units * max(0, (target - observed in-stock)/100) * estimated unit price
  * assumed recovery fraction.

Assumptions: forecast is a full-availability demand proxy; availability is
proportional to demand opportunities; sales/unit price is meaningful; recovery
absorbs substitutions and non-converting demand. These are NOT confirmed facts.
No annualization: daily source consists of 52 sampled dates, not daily records.
"""
from __future__ import annotations
import numpy as np
import pandas as pd


def price_reference(full_daily: pd.DataFrame):
    """Use positive sales and units only; weighted average price is sales/units.

    First look up a store-item price from all sampled dates; if no valid sale
    at that pair, use the item-wide price from other stores. No generic brand
    or category fallback; missing prices stay unestimated.
    """
    sold = full_daily.loc[
        full_daily['sales_amt'].gt(0) & full_daily['unit_qty'].gt(0),
        ['store_id','item_id','sales_amt','unit_qty']
    ]
    pair = sold.groupby(['store_id','item_id'], observed=True).agg(
        positive_sales=('sales_amt','sum'), positive_units=('unit_qty','sum')
    ).reset_index()
    pair['store_item_price'] = pair['positive_sales'] / pair['positive_units']
    item = sold.groupby('item_id',observed=True).agg(
        positive_sales=('sales_amt','sum'), positive_units=('unit_qty','sum')
    ).reset_index()
    item['item_price'] = item['positive_sales'] / item['positive_units']
    return pair[['store_id','item_id','store_item_price']], item[['item_id','item_price']]


def make_model_rows(daily: pd.DataFrame, pair_prices: pd.DataFrame,
                    item_prices: pd.DataFrame, target: float=95):
    """Return lean scenario rows, including *non-eligible* rows for coverage.

    A target below a row's observed availability implies no opportunity for
    that row. Invalid/missing demand, availability, or prices are excluded.
    """
    dimensions=['date','store_id','item_id','brand','category_desc','item_desc','vendor']
    numerical=['sales_amt','unit_qty','instock_pct','fcst_dmand_each_qty',
               'on_hand_qty','in_pipe_qty','in_trnst_qty','on_order_qty',
               'in_whse_qty','merchandiser_minutes_SYNTHETIC']
    other=['carry_status_desc','sys_repl_desc','delivery_days_SYNTHETIC',
           'avg_delivery_time_SYNTHETIC']
    keep=[x for x in dimensions+numerical+other if x in daily.columns]
    rows=daily[keep].copy()
    rows=rows.merge(pair_prices,how='left',on=['store_id','item_id'],validate='many_to_one',sort=False)
    rows=rows.merge(item_prices,how='left',on='item_id',validate='many_to_one',sort=False)
    rows['estimated_price']=rows['store_item_price'].fillna(rows['item_price'])
    rows['price_source']=np.select(
        [rows['store_item_price'].notna(), rows['item_price'].notna()],
        ['Store-item history','Item-wide fallback'],default='Unavailable'
    )
    rows.drop(columns=['store_item_price','item_price'],inplace=True)
    valid_instock=rows['instock_pct'].between(0,100,inclusive='both')
    valid_forecast=rows['fcst_dmand_each_qty'].ge(0)
    valid_price=rows['estimated_price'].gt(0)&np.isfinite(rows['estimated_price'])
    rows['valid_instock']=valid_instock
    rows['eligible']=valid_instock & valid_forecast & valid_price
    rows['positive_sales_at_zero_availability']=(rows['instock_pct'].eq(0) & rows['sales_amt'].gt(0))
    rows['gap_fraction']=((float(target)-rows['instock_pct']).clip(lower=0)/100).where(rows['eligible'],0.0)
    rows['potential_units_100']=np.where(rows['eligible'], rows['fcst_dmand_each_qty'].fillna(0)*rows['gap_fraction'],0.0)
    rows['potential_sales_100']=rows['potential_units_100']*rows['estimated_price'].fillna(0)
    rows['weighted_instock_numer']=np.where(valid_instock & rows['fcst_dmand_each_qty'].gt(0),
                    rows['instock_pct'].fillna(0)*rows['fcst_dmand_each_qty'].fillna(0),0.0)
    rows['weighted_instock_denom']=np.where(valid_instock & rows['fcst_dmand_each_qty'].gt(0),
                    rows['fcst_dmand_each_qty'].fillna(0),0.0)
    return rows


def summarize_model(rows: pd.DataFrame, dims: list[str],target:float=95):
    if rows.empty:
        return pd.DataFrame(columns=dims+['sales','avg_instock','coverage_pct','model_coverage_pct',
                                          'demand_weighted_instock','gap_to_target_pp','potential_sales_100'])
    g=rows.groupby(dims,observed=True,dropna=False).agg(
        sales=('sales_amt','sum'), units=('unit_qty','sum'),
        avg_instock=('instock_pct','mean'),
        observed=('instock_pct','count'), records=('item_id','size'),
        usable=('eligible','sum'),
        potential_sales_100=('potential_sales_100','sum'),
        potential_units_100=('potential_units_100','sum'),
        dwn=('weighted_instock_numer','sum'), dwd=('weighted_instock_denom','sum'),
        zero_rate_positive_sales=('positive_sales_at_zero_availability','sum'),
        stores=('store_id','nunique'), items=('item_id','nunique'),
    ).reset_index()
    g['coverage_pct']=100*g['observed']/g['records']
    g['model_coverage_pct']=100*g['usable']/g['records']
    g['demand_weighted_instock']=np.where(g['dwd']>0,g['dwn']/g['dwd'],np.nan)
    g['gap_to_target_pp']=(float(target)-g['avg_instock']).clip(lower=0)
    g.drop(columns=['dwn','dwd'],inplace=True)
    return g


def add_ftpr(brand_summary: pd.DataFrame, ftpr: pd.DataFrame):
    """Join FTPR after aggregating it to brand; NEVER replicate pair records across dates."""
    if ftpr is None or ftpr.empty:
        for col in ['ftpr','ftpr_coverage_pct','ftpr_pairs','ftpr_orders','nil_pick']:
            brand_summary[col]=np.nan
        return brand_summary
    f=ftpr.groupby('brand',observed=True).agg(
        ftpr=('ftpr_pct_display','mean'),
        valid_ftpr=('ftpr_pct_display','count'),
        ftpr_pairs=('item_id','size'),
        ftpr_orders=('order_qty','sum'),
        nil_pick=('nil_pick_rate_pct_display','mean')
    ).reset_index()
    f['ftpr_coverage_pct']=100*f['valid_ftpr']/f['ftpr_pairs']
    f.drop(columns='valid_ftpr',inplace=True)
    return brand_summary.merge(f,on='brand',how='left',validate='one_to_one')


def model_check(rows):
    count=len(rows)
    return {
        'rows':count,
        'eligible':int(rows['eligible'].sum()),
        'eligible_pct':float(100*rows['eligible'].mean()) if count else np.nan,
        'missing_availability':int(rows['instock_pct'].isna().sum()),
        'missing_forecast':int(rows['fcst_dmand_each_qty'].isna().sum()),
        'no_price':int(rows['estimated_price'].isna().sum()),
        'zero_rate_positive_sales':int(rows['positive_sales_at_zero_availability'].sum()),
        'dollar_full_recovery':float(rows['potential_sales_100'].sum()),
        'fallback_price':int(((rows['price_source']=='Item-wide fallback')&rows['eligible']).sum()),
    }
