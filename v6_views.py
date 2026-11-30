"""V6 views: open-Thursday annualization and observed-sales benchmark.

Never treat extrapolated numbers as observed/audited annual sales or lost sales.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from annual_model import healthy_sales_benchmark, sample_calendar_info, CLOSED_DATES
from visuals import BLUE, GOLD, NAVY, TEAL, metric_color, style_plot


def dollars(n):
    if not pd.notna(n): return '—'
    return f'${n/1e6:,.2f}M' if abs(n) >= 1e6 else (f'${n/1e3:,.0f}K' if abs(n) >= 1e3 else f'${n:,.0f}')


def summary_table(groups: pd.DataFrame, dims, method, recover, annual_factor):
    col=f'{method}_sample_opportunity'
    x=groups.groupby(dims, observed=True).agg(
        observed_sample_opportunity=(col,'sum'),
        low_availability_rows=('low_avail_obs','sum'),
        benchmarked_rows=('model_ready_obs','sum'),
        store_item_pairs=('item_id','size'),
    ).reset_index()
    x['annualized_gross_opportunity']=x['observed_sample_opportunity']*annual_factor if pd.notna(annual_factor) else np.nan
    x['annualized_recovery_scenario']=x['annualized_gross_opportunity']*recover/100
    return x.sort_values('observed_sample_opportunity',ascending=False)


def annualization_view(daily, full_daily, v5_model_rows, target, recovery, date_is_full):
    st.subheader('V6 · Annualization & historical-sales opportunity')
    st.caption('Sales are daily Thursday samples, not weekly totals. This view keeps recorded data separate from modeled annual equivalents and does not scale service-level percentages.')
    context=sample_calendar_info(full_daily)
    multiplier=context['annual_factor'] if context['complete_sample'] and date_is_full else np.nan
    if not context['complete_sample']:
        st.warning('The uploaded file does not have the expected 52 Thursdays including two closure dates; annualized values are disabled until the sample calendar is confirmed.')
    elif not date_is_full:
        st.warning('A shortened date filter is active. Full-year annualization is disabled for this selection. Reset the date filter to view annualized scenarios.')
    open_mask=~daily['date'].dt.strftime('%Y-%m-%d').isin(CLOSED_DATES)
    d=daily.loc[open_mask]
    observed_sales=float(daily['sales_amt'].sum())
    open_day_sales=float(d['sales_amt'].sum())
    annualized_sales=open_day_sales*multiplier if pd.notna(multiplier) else np.nan
    a,b,c,dcol=st.columns(4)
    a.metric('Recorded sales · Thursday samples',dollars(observed_sales))
    b.metric('Open-Thursday observations',f'{context["open_sample_dates"]:,}')
    c.metric('Estimated annual sales',dollars(annualized_sales))
    dcol.metric('Extrapolation factor',f'{multiplier:.2f}×' if pd.notna(multiplier) else '—')
    st.markdown('**Annualization assumption:** 365 calendar days − 2 store closures = **363 assumed trading days**; 50 sampled open Thursdays. Estimated annualized sales = sales on those 50 Thursdays × **363 ÷ 50 = 7.26**. This assumes Thursdays approximate average open-day demand, which may be wrong due to weekday mix, holidays, and seasonality.')
    st.caption('Raw dates include Thanksgiving (Nov 27, 2025) and Christmas (Dec 25, 2025), when sales were near zero. They are excluded from normal trading-day extrapolation and both opportunity models, but remain visible in the raw sales trend.')

    st.markdown('### Estimate opportunity from **actual sales when inventory was healthy**')
    left,right=st.columns([1,1])
    method=left.radio('Healthy sales benchmark',options=['median','mean'],
        index=0,horizontal=True,key='v6_benchmark_method',
        help='For each store–product, use observed sales on dates with availability at least as high as the chosen target.')
    min_healthy=right.number_input('Minimum healthy observations / store–product',min_value=3,max_value=30,value=8,step=1,key='v6_minhealthy')
    with st.spinner('Comparing each store–product to its healthy-inventory history…'):
        groups, audit=healthy_sales_benchmark(daily,target=target,min_healthy=min_healthy)
    mdn=float(groups['median_sample_opportunity'].sum()) if len(groups) else 0.
    avg=float(groups['mean_sample_opportunity'].sum()) if len(groups) else 0.
    selected=float(groups[f'{method}_sample_opportunity'].sum()) if len(groups) else 0.
    m1,m2,m3,m4=st.columns(4)
    m1.metric('Observed-date benchmark gaps',dollars(selected))
    m2.metric('Annualized gross scenario',dollars(selected*multiplier) if pd.notna(multiplier) else '—')
    m3.metric(f'Annualized @ {recovery}% recovery',dollars(selected*multiplier*recovery/100) if pd.notna(multiplier) else '—')
    m4.metric('Below-target observations benchmarked',
              f'{audit["benchmarked_below_target_rows"]:,} / {audit["valid_below_target_rows"]:,}')
    if pd.notna(multiplier):
        st.caption(f'Median benchmark: {dollars(mdn*multiplier)} annualized gross; mean benchmark: {dollars(avg*multiplier)} annualized gross. They are **alternative calculations**, not a statistically defined confidence interval. Recovery-rate assumption is adjustable in the sidebar.')
    st.markdown('**What is measured:** observed sales, observed in-stock rates, and the corresponding sampled dates. **What is modeled:** sales shortfalls against each store–product’s healthy-availability history, adjusted from typical healthy availability to the selected {0}% target. Negative and positive daily deviations offset at the store–product level before positive net gaps are totaled.'.format(target))
    st.info('This method can be biased by promotions, demand spikes that cause stockouts, assortment changes, and day-of-year effects. The benchmark is **not a causal counterfactual**. No sales shortfall is assigned where a product lacks enough healthy observations or availability/sales data.')

    st.markdown('### Brand and store rankings · based on historical healthy-sales gap')
    if groups.empty:
        st.info('No eligible store–product comparisons under current filters and assumptions.')
    else:
        brand=summary_table(groups,['brand'],method,recovery,multiplier)
        store=summary_table(groups,['store_id'],method,recovery,multiplier)
        metric_name='annualized_recovery_scenario' if pd.notna(multiplier) else 'observed_sample_opportunity'
        ranked=brand.head(15).iloc[::-1]
        fig=go.Figure(go.Bar(
            x=ranked[metric_name], y=ranked['brand'].astype(str), orientation='h',marker_color=BLUE,
            hovertemplate='%{y}<br>Modeled opportunity: $%{x:,.0f}<extra></extra>'))
        fig.update_layout(title='Highest modeled brand opportunities · '+('annualized recovery scenario' if pd.notna(multiplier) else 'sampled dates'))
        fig.update_xaxes(title='Modeled additional sales ($)',tickprefix='$')
        fig.update_yaxes(title='',automargin=True)
        st.plotly_chart(style_plot(fig,570),use_container_width=True)
        l,r=st.columns(2)
        with l:
            st.markdown('**Brands** — sortable')
            st.dataframe(brand.rename(columns={
              'observed_sample_opportunity':'Sampled gross gap ($)',
              'annualized_gross_opportunity':'Annualized gross ($)',
              'annualized_recovery_scenario':'Annualized recovery ($)',
              'benchmarked_rows':'Benchmarked low dates',
            }),hide_index=True,use_container_width=True,height=360)
        with r:
            st.markdown('**Stores** — sortable')
            st.dataframe(store.rename(columns={
              'observed_sample_opportunity':'Sampled gross gap ($)',
              'annualized_gross_opportunity':'Annualized gross ($)',
              'annualized_recovery_scenario':'Annualized recovery ($)',
              'benchmarked_rows':'Benchmarked low dates',
            }),hide_index=True,use_container_width=True,height=360)
        download=groups.copy()
        download['annualized_gross']=download[f'{method}_sample_opportunity']*multiplier if pd.notna(multiplier) else np.nan
        st.download_button('↓ Export store–product benchmark audit (CSV)',download.to_csv(index=False).encode('utf-8'),
                           file_name='v6_historical_sales_benchmarks.csv',mime='text/csv',key='v6_benchmark_csv')

    st.markdown('### Compare against the older forecast-demand model')
    # The app excludes the two store-closure dates before passing these rows.
    forecast_sample_full=float(v5_model_rows['potential_sales_100'].sum()) if len(v5_model_rows) else 0.
    forecast_annual_full=forecast_sample_full*multiplier if pd.notna(multiplier) else np.nan
    fc1,fc2,fc3=st.columns(3)
    fc1.metric('Forecast model · sampled gross',dollars(forecast_sample_full))
    fc2.metric('Forecast model · annualized gross',dollars(forecast_annual_full))
    fc3.metric(f'Forecast model · {recovery}% recovery',dollars(forecast_annual_full*recovery/100))
    st.warning('The forecast method and historical-sales method are **not interchangeable**. They measure different hypothetical opportunities, so their disagreement is a reason for sensitivity analysis—not evidence that either number is an audited loss. Both exclude closure dates; only these scenario **dollars** are extrapolated. In-stock, FTPR and nil-pick rates are never multiplied.')
    with st.expander('Model quality, assumptions and exclusions',expanded=False):
        st.write({
            'Source dates':context['dates'],
            'Sampled normal Thursdays':context['open_sample_dates'],
            'Closed holiday Thursdays':context['closed_sample_dates'],
            'Annualization factor':multiplier,
            'Below-target observations with valid sales + availability':audit['valid_below_target_rows'],
            'Of those, with sufficient healthy sales benchmark':audit['benchmarked_below_target_rows'],
            'Store-item pairs with eligible benchmarks':audit['eligible_store_items'],
            'Below-target store-item pairs considered':audit['low_availability_store_items'],
            'Excluded zero-in-stock yet positive-sales observations':audit['excluded_zero_positive'],
            'Net observed-sales deviation before store-item flooring (mean)':audit['mean_net_total_pre_floor'],
            'Net observed-sales deviation before store-item flooring (median)':audit['median_net_total_pre_floor'],
        })
        st.caption('Missing rates are not zeros; 0%-in-stock with positive sales is flagged as inconsistent. Model excludes nonholiday rows with this conflict. Totals cannot be treated as full-year realized sales, and 363 trading days is an explicit assumption based on the two known closures.')
