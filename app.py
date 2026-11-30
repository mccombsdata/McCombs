"""Fixing the Fizz | streamlined, client-facing Streamlit application.

Eight client-facing views; no uploaded CSV data bundled or persisted.
Source grain: store x item x sampled Thursday; FTPR: store x item six-week summary.
All lost-sales estimates are scenarios, not measured losses.
"""
from __future__ import annotations

import io
import hashlib
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analysis import load_daily, load_ftpr, summarized, ftpr_summary, align_ftpr, mismatch_stats
from annual_model import CLOSED_DATES, sample_calendar_info, healthy_sales_benchmark
from opportunity import price_reference, make_model_rows, summarize_model, add_ftpr, model_check
from visuals import metric_color, style_ratings, style_plot, availability_matrix, tinted

BURNT = '#BF5700'  # Official Texas McCombs burnt orange
CHARCOAL = '#333F48'
MUTED = '#69747B'
MIST = '#F8F4EF'
GRID = '#EEE6DF'
RED = '#D54C4C'
BLUE = '#2268C5'
GRAY = '#A6B1C0'
SECTIONS = ['Overview', 'Annualized Impact', 'Forecast Simulator',
            'Brand Leaderboard', 'Store × Brand Heatmap',
            'Store × Vendor Heatmap', 'Vendor Leaderboard', 'FTPR']

st.set_page_config(page_title='Fixing the Fizz | Retail Availability Insights',
                   page_icon='🥤', layout='wide', initial_sidebar_state='expanded')

st.markdown("""<style>
.block-container {max-width:1440px;padding-top:1.35rem;padding-bottom:2.25rem;}
[data-testid="stSidebar"] {background:#FAF7F3;border-right:1px solid #EFE7E0;}
[data-testid="stMetric"] {background:#fff;border:1px solid #EAE3DB;
  padding:14px 16px 10px;border-radius:11px;box-shadow:0 2px 10px rgba(51,63,72,.025);}
[data-testid="stMetricLabel"] {color:#68747D;font-size:.80rem;font-weight:600;}
[data-testid="stMetricValue"] {font-size:1.66rem;font-weight:700;color:#333F48;}
[data-testid="stTabs"] [role="tab"] {font-weight:650;font-size:.90rem;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {color:#BF5700;border-bottom-color:#BF5700;}
.header {padding:5px 0 16px 19px;border-left:5px solid #BF5700;margin-bottom:12px;}
.header .eyebrow {font-size:.72rem;font-weight:750;letter-spacing:.13em;
  text-transform:uppercase;color:#BF5700;}
.header h1 {font-size:2.15rem;margin:.20rem 0 .18rem;font-weight:760;color:#333F48;}
.header p {font-size:.91rem;color:#6D777D;margin:0;}
.note {font-size:.80rem;color:#6F777D;margin:.45rem 0;}
.legend {display:flex;gap:13px;flex-wrap:wrap;font-size:.72rem;color:#63717A;margin:.3rem 0 1.1rem;}
.legend .swatch {display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;}
.panel-head {font-size:1.02rem;font-weight:680;color:#333F48;margin:.4rem 0 .1rem;}
hr {border-color:#EFE7E0;}
</style>""", unsafe_allow_html=True)


@st.cache_data(scope='session', show_spinner='Reading sales data…', max_entries=1)
def read_daily(raw: bytes) -> pd.DataFrame:
    return load_daily(io.BytesIO(raw))


@st.cache_data(scope='session', show_spinner='Reading fulfillment data…', max_entries=1)
def read_ftpr(raw: bytes) -> pd.DataFrame:
    return load_ftpr(io.BytesIO(raw))


def dollar(v) -> str:
    """Client display only: whole-dollar amounts with thousands separators."""
    if pd.isna(v) or not np.isfinite(float(v)):
        return '—'
    return f'${float(v):,.0f}'


def pct(v) -> str:
    """Percentages use one decimal place everywhere in the UI."""
    return '—' if pd.isna(v) else f'{float(v):.1f}%'


def table_formatters(frame: pd.DataFrame) -> dict:
    """Return formatting rules without altering numeric data or its sorting.

    Percentages are already stored on a 0–100 scale (not 0–1), and dollars
    are stored in USD. Keep the raw numeric values for ranking and CSV export.
    """
    formats = {}
    for col in frame.columns:
        if not pd.api.types.is_numeric_dtype(frame[col]):
            continue
        name = str(col).lower()
        if name in ('store_id', 'item_id') or name.endswith('_id'):
            continue  # Identifiers are labels, not quantities.
        is_percent = (
            '%' in name or 'pct' in name or 'rate' in name
            or 'instock' in name or 'in-stock' in name
            or 'ftpr' in name or 'nil-pick' in name
            or 'pre-sub' in name or 'presub' in name
        )
        is_money = (
            '$' in name or 'sales' in name or 'revenue' in name
            or 'opportunity' in name or 'shortfall' in name
            or 'recovered' in name or 'gross' in name
            or 'sampled_gap' in name or 'price' in name
        )
        if is_percent:
            # "pp" is a difference in percentage points, not a relative percent.
            formats[col] = '{:,.1f} pp' if '(pp)' in name else '{:,.1f}%'
        elif is_money:
            formats[col] = '${:,.0f}'
        else:
            formats[col] = '{:,.0f}'
    return formats


def plot(fig, *, key: str):
    st.plotly_chart(fig, use_container_width=True, key=key)


def small_note(text: str):
    st.caption(text)


def download(frame: pd.DataFrame, file_name: str, key: str):
    st.download_button('Download table as CSV', data=frame.to_csv(index=False).encode('utf-8'),
                       file_name=file_name, mime='text/csv', key=key,
                       help='Please handle exported project data according to sponsor requirements.')


def metric_table(frame:pd.DataFrame, color_map:dict|None=None,
                 *, cov_col='coverage_pct', threshold=0, key='table', height=420,
                 on_select='ignore', per_metric_coverage:dict|None=None):
    if per_metric_coverage:
        styler=frame.style
        for col,metric in (color_map or {}).items():
            if col not in frame.columns: continue
            cover_col=per_metric_coverage.get(col,cov_col)
            cov=frame[cover_col] if cover_col in frame.columns else None
            def paint(series, metric=metric, cov=cov):
                return [f'background-color: {tinted(metric_color(v, metric, cov.iloc[i] if cov is not None else None, threshold))}; color: #333F48'
                        for i,v in enumerate(series)]
            styler=styler.apply(paint,axis=0,subset=[col])
    else:
        styler=style_ratings(frame, color_map or {},
                         coverage_col=cov_col if cov_col in frame else None,
                         min_coverage=threshold)
    # Format every client-facing table consistently; colors and raw values remain intact.
    styler = styler.format(table_formatters(frame), na_rep='—')
    return st.dataframe(styler, hide_index=True, use_container_width=True,
                        height=height, key=key, on_select=on_select,
                        selection_mode='single-row' if on_select!='ignore' else 'multi-row')


def simple_plotly(fig, height=350):
    fig=style_plot(fig,height)
    fig.update_layout(title=None, margin=dict(l=5,r=22,t=12,b=20),
        font=dict(family='Arial, sans-serif',size=12,color=CHARCOAL))
    return fig


def brand_bars(df:pd.DataFrame, label:str, value:str, *, color='brand', limit=10,
               order='largest', units='$', x_title='', height=None):
    """Concise horizontal ranking; burnt orange for dollars, graded for percentages."""
    if df.empty:
        return simple_plotly(go.Figure(),290)
    s=df.dropna(subset=[value]).copy()
    s=s.sort_values(value, ascending=(order=='smallest')).head(limit).iloc[::-1]
    colors=[metric_color(v, 'availability') for v in s[value]] if color=='performance' else [BURNT]*len(s)
    fig=go.Figure(go.Bar(x=s[value],y=s[label].astype(str),orientation='h',
        marker_color=colors,marker_line_width=0,
        text=[f'{v:.1f}%' if units=='%' else dollar(v) for v in s[value]],
        textposition='outside',cliponaxis=False,
        hovertemplate=('%{y}<br>Value: %{x:.1f}%<extra></extra>' if units=='%'
                       else '%{y}<br>Value: $%{x:,.0f}<extra></extra>')))
    fig.update_layout(showlegend=False)
    fig.update_xaxes(title=x_title, ticksuffix='%' if units=='%' else '',
                     tickprefix='$' if units=='$' else '', tickformat=',.1f' if units=='%' else ',.0f',
                     showgrid=False,
                     range=[0,105] if units=='%' else None)
    fig.update_yaxes(title='',automargin=True)
    fig = simple_plotly(fig,height or max(310,44*len(s)+60))
    if units == '$':
        fig.update_layout(margin=dict(l=5,r=135,t=12,b=20))
    return fig


def sales_trend(daily:pd.DataFrame):
    by=daily.groupby('date',observed=True,as_index=False).agg(sales=('sales_amt','sum')).sort_values('date')
    closed=by['date'].dt.strftime('%Y-%m-%d').isin(CLOSED_DATES)
    fig=go.Figure()
    fig.add_scatter(x=by['date'],y=by['sales'],mode='lines+markers',
        line=dict(color=BURNT,width=2.7), marker=dict(color=np.where(closed,RED,BURNT),size=6),
        fill='tozeroy',fillcolor='rgba(191,87,0,.08)',name='Recorded sales',
        hovertemplate='%{x|%b %d, %Y}<br>Recorded sales: $%{y:,.0f}<extra></extra>')
    fig.update_xaxes(title='',showgrid=False)
    fig.update_yaxes(title='Recorded Thursday sales',tickprefix='$',tickformat=',.0f',rangemode='tozero')
    return simple_plotly(fig,370)


def legend():
    swatches=[('#D54C4C','Below 70%'),('#EA925A','70–80%'),('#E8C163','80–90%'),
              ('#61AEC0','90–95%'),('#2268C5','95%+'),('#A6B1C0','Missing / low coverage')]
    body=''.join(f'<span><i class="swatch" style="background:{c}"></i>{label}</span>' for c,label in swatches)
    st.markdown(f'<div class="legend">{body}</div>',unsafe_allow_html=True)


def section_title(title, context=None):
    st.markdown(f'<div class="panel-head">{title}</div>',unsafe_allow_html=True)
    if context: st.caption(context)


def closed_mask(df):
    return df['date'].dt.strftime('%Y-%m-%d').isin(CLOSED_DATES)


def sample_sales(daily):
    return float(daily['sales_amt'].sum())


def safe_group_model(daily, target, min_healthy):
    return healthy_sales_benchmark(daily,target=target,min_healthy=min_healthy)


def row_index(event):
    """st.dataframe selection event varies slightly across Streamlit versions."""
    try:
        selected=event.selection.rows
    except (AttributeError,TypeError,KeyError):
        return None
    return int(selected[0]) if selected else None


st.markdown('''<div class="header"><div class="eyebrow">Texas McCombs · MBA+ Consulting</div>
<h1>Fixing the Fizz</h1><p>Retail sales, inventory availability &amp; online fulfillment</p></div>''',
unsafe_allow_html=True)

st.sidebar.markdown('### Data')
input_daily=st.sidebar.file_uploader('Sales & inventory CSV',type=['csv'],key='daily_file')
input_ftpr=st.sidebar.file_uploader('Online fulfillment CSV',type=['csv'],key='ftpr_file')
if input_daily is None or input_ftpr is None:
    st.info('Upload both project datasets in the sidebar to view the dashboard.')
    st.caption('Files are processed on Streamlit Cloud during your session; no data is bundled into the repository.')
    st.stop()

try:
    full_daily=read_daily(input_daily.getvalue())
    full_ftpr=read_ftpr(input_ftpr.getvalue())
except Exception as e:
    st.error(f'Could not read the uploaded CSV files: {e}')
    st.stop()

st.sidebar.markdown('### Filters')
all_categories=sorted(full_daily['category_desc'].dropna().astype(str).unique().tolist())
all_brands=sorted(full_daily['brand'].dropna().astype(str).unique().tolist())
all_vendors=sorted(full_daily['vendor'].dropna().astype(str).unique().tolist())
all_stores=sorted(full_daily['store_id'].dropna().astype(str).unique().tolist())
selected_categories=st.sidebar.multiselect('Category',all_categories,key='scope_categories',placeholder='All categories')
selected_vendors=st.sidebar.multiselect('Vendor',all_vendors,key='scope_vendors',placeholder='All vendors')
selected_brands=st.sidebar.multiselect('Brand',all_brands,key='scope_brands',placeholder='All brands')
selected_stores=st.sidebar.multiselect('Store',all_stores,key='scope_stores',placeholder='All stores')
with st.sidebar.expander('Advanced filters',expanded=False):
    start=full_daily['date'].min().date(); end=full_daily['date'].max().date()
    dates=st.date_input('Recorded sales dates',(start,end),min_value=start,max_value=end,key='scope_dates')
    min_coverage=st.slider('Minimum in-stock coverage (%)',0,100,70,5,key='coverage_limit')

if st.sidebar.button('Reset filters',use_container_width=True):
    for k in ('scope_categories','scope_vendors','scope_brands','scope_stores','scope_dates','coverage_limit'):
        st.session_state.pop(k,None)
    st.rerun()


def apply_dim_filters(df):
    for column,selection in [('category_desc',selected_categories),
                             ('vendor',selected_vendors),('brand',selected_brands),('store_id',selected_stores)]:
        if selection:
            df=df[df[column].astype(str).isin(selection)]
    return df

scope_daily=apply_dim_filters(full_daily)
ftpr=apply_dim_filters(full_ftpr)
full_dates=(isinstance(dates,(list,tuple)) and len(dates)==2 and dates[0]==start and dates[1]==end)
daily=scope_daily
if isinstance(dates,(list,tuple)) and len(dates)==2:
    daily=daily[daily['date'].between(pd.Timestamp(dates[0]),pd.Timestamp(dates[1]))]
if daily.empty and ftpr.empty:
    st.warning('No records match these filters. Try resetting them.')
    st.stop()

calendar=sample_calendar_info(full_daily)
annual_factor=calendar['annual_factor'] if calendar['complete_sample'] and full_dates else np.nan
open_daily=daily.loc[~closed_mask(daily)]
annual_sales=float(open_daily['sales_amt'].sum())*annual_factor if pd.notna(annual_factor) else np.nan
recorded_sales=sample_sales(daily)

st.sidebar.caption(f'{daily["vendor"].nunique():,} vendors · {daily["brand"].nunique():,} brands · {daily["store_id"].nunique():,} stores in selected sales scope')
st.sidebar.caption('Uploads are session-based. Confirm external cloud processing is authorized before sharing project data.')

legend()
# Streamlit 1.55+ supports lazy tabs: only the active tab performs expensive analysis.
views=st.tabs(SECTIONS,on_change='rerun',key='dashboard_section')
active=st.session_state.get('dashboard_section') or 'Overview'

# Persist analytical inputs separately from the simulator's transient widget keys.
st.session_state.setdefault('opportunity_target',95)
st.session_state.setdefault('recovery_assumption',50)
target=float(st.session_state['opportunity_target'])
recovery=float(st.session_state['recovery_assumption'])


def get_model_rows(target):
    """Build pricing/model rows only on tabs that need them, scoped to this session."""
    signature=hashlib.sha256(input_daily.getvalue()).hexdigest()
    if st.session_state.get('_pricing_hash')!=signature:
        pair,item=price_reference(full_daily)
        st.session_state['_price_pair']=pair
        st.session_state['_price_item']=item
        st.session_state['_pricing_hash']=signature
    return make_model_rows(open_daily,st.session_state['_price_pair'],st.session_state['_price_item'],target=target)


# ----------------------------------------------------------------------
# 1. Overview
# ----------------------------------------------------------------------
with views[0]:
    if active=='Overview':
        base_groups,audit=safe_group_model(daily,target=95,min_healthy=8)
        gross=float(base_groups['median_sample_opportunity'].sum()) if len(base_groups) else 0.0
        recovered=gross*annual_factor*.5 if pd.notna(annual_factor) else np.nan
        st.markdown('### Executive overview')
        a,b,c,d=st.columns(4,gap='medium')
        a.metric('Recorded sales',dollar(recorded_sales))
        b.metric('Estimated annual sales',dollar(annual_sales))
        c.metric('Observed in-stock',pct(daily['instock_pct'].mean()) if len(daily) else '—')
        d.metric('Modeled annual opportunity',dollar(recovered))
        st.caption('Sales reflect weekly Thursday snapshots. Annual estimates require the full date range; opportunity uses historical healthy-availability sales and an illustrative 50% recovery assumption.')
        left,right=st.columns([1.65,1],gap='large')
        with left:
            section_title('Sales trend','Observed sales each sampled Thursday · not complete weekly totals')
            if len(daily): plot(sales_trend(daily),key='overview_trend')
        with right:
            section_title('Opportunity concentration','Leading brands by historical-sales benchmark · annualized at 50% recovery')
            if len(base_groups) and pd.notna(annual_factor):
                top=base_groups.groupby('brand',observed=True,as_index=False).agg(
                    opp=('median_sample_opportunity','sum'))
                top['opp']=top['opp']*annual_factor*.5
                plot(brand_bars(top,'brand','opp',limit=7),key='overview_opportunity')
            else:
                st.info('Full-period annualization is unavailable for this date selection.')
        if len(daily):
            with st.expander('More overview detail',expanded=False):
                summary=summarized(daily,'category_desc').sort_values('sales',ascending=False)
                summary['coverage_pct']=100-summary['missing_instock_pct']
                metric_table(summary[['category_desc','sales','avg_instock','coverage_pct','products']],
                            {'avg_instock':'availability'},key='overview_categories',height=330,
                            threshold=min_coverage)


# ----------------------------------------------------------------------
# 2. Annualized Impact
# ----------------------------------------------------------------------
with views[1]:
    if active=='Annualized Impact':
        st.markdown('### Annualized impact')
        a,b,c=st.columns(3,gap='medium')
        a.metric('Recorded Thursday sales',dollar(recorded_sales))
        b.metric('Estimated annual sales',dollar(annual_sales))
        c.metric('Open-day extrapolation',f'{annual_factor:.2f}×' if pd.notna(annual_factor) else '—')
        st.caption('363 assumed open trading days ÷ 50 observed open Thursdays = 7.26×. The multiplier assumes sampled Thursdays approximate other trading days.')
        method=st.segmented_control('Historical healthy-sales benchmark',
                   options=['Median','Mean'],default='Median',key='benchmark_method') or 'Median'
        groups,audit=safe_group_model(daily,target=95,min_healthy=8)
        median=float(groups['median_sample_opportunity'].sum()) if len(groups) else 0.0
        mean=float(groups['mean_sample_opportunity'].sum()) if len(groups) else 0.0
        chosen=median if method=='Median' else mean
        x,y,z=st.columns(3,gap='medium')
        x.metric('Sampled gross shortfall',dollar(chosen))
        y.metric('Annualized gross scenario',dollar(chosen*annual_factor) if pd.notna(annual_factor) else '—')
        z.metric('Annualized at 50% recovery',dollar(chosen*annual_factor*.5) if pd.notna(annual_factor) else '—')
        st.caption('Historical sales method: each store-item is benchmarked against its own ≥95%-availability observations (minimum eight). Negative and positive deviations offset within each store-item before positive gaps are summed.')
        if len(groups):
            rank=groups.groupby('brand',observed=True,as_index=False).agg(
                  sampled_gap=(f'{method.lower()}_sample_opportunity','sum'))
            rank['Annualized gross ($)']=rank['sampled_gap']*annual_factor if pd.notna(annual_factor) else np.nan
            rank['Annualized recovered ($)']=rank['Annualized gross ($)']*.5
            section_title('Brands contributing to modeled shortfalls')
            if pd.notna(annual_factor):
                plot(brand_bars(rank.rename(columns={'Annualized recovered ($)':'opportunity'}),
                                'brand','opportunity',limit=12),key='annual_brand')
            else:
                st.info('Annualized dollars are disabled for partial date selections.')
            with st.expander('Detailed results and model coverage',expanded=False):
                metric_table(rank.sort_values('sampled_gap',ascending=False),
                             key='annual_detail_table',height=360)
                st.caption(f'Benchmarked below-target rows: {audit["benchmarked_below_target_rows"]:,} of {audit["valid_below_target_rows"]:,}. Positive sales with 0% in-stock are excluded from this historical benchmark.')
                download(rank,'historical_sales_opportunity_by_brand.csv','annual_detail_download')
        else:
            st.info('No eligible historical comparisons for the current filters.')
        st.caption('This is an exploratory comparison, not a causal lost-sales estimate. Seasonal demand, promotions, and stockout-related demand spikes can affect results.')


# ----------------------------------------------------------------------
# 3. Forecast Simulator
# ----------------------------------------------------------------------
with views[2]:
    if active=='Forecast Simulator':
        st.markdown('### Forecast-based opportunity simulator')
        st.caption('Explore a potential sales-recovery scenario using forecast demand, historical selling prices, and observed in-stock gaps.')
        l,r=st.columns(2,gap='large')
        with l:
            t=st.slider('Availability target',70,100,int(target),1,key='forecast_target_control')
        with r:
            rc=st.slider('Assumed opportunity recovery',0,100,int(recovery),5,key='forecast_recovery_control')
        st.session_state['opportunity_target']=t
        st.session_state['recovery_assumption']=rc
        target=float(t); recovery=float(rc)
        rows=get_model_rows(target)
        check=model_check(rows)
        gross=float(check['dollar_full_recovery'])
        mult=annual_factor if pd.notna(annual_factor) else 1.0
        label='annualized' if pd.notna(annual_factor) else 'sampled dates'
        a,b,c=st.columns(3,gap='medium')
        a.metric(f'Modeled gross · {label}',dollar(gross*mult))
        b.metric(f'At {int(recovery)}% recovery',dollar(gross*mult*recovery/100))
        c.metric('Eligible observations',pct(check['eligible_pct']))
        section_title('Recovery scenarios')
        scenarios=pd.DataFrame({'Scenario':['Conservative · 25%','Base · 50%','Optimistic · 75%'],
                                'value':[gross*mult*v for v in (.25,.5,.75)]})
        plot(brand_bars(scenarios,'Scenario','value',limit=3,height=235),key='forecast_scenarios')
        st.caption('These are sensitivity cases, not statistical confidence bounds. Target and recovery assumptions are not Walmart-approved performance standards.')
        section_title('Where the opportunity is concentrated')
        mode=st.segmented_control('Group results by',options=['Brand','Store','Product × store'],
                                  default='Brand',key='opportunity_grain') or 'Brand'
        dims={'Brand':['brand'],'Store':['store_id'],
              'Product × store':['brand','store_id','item_id']}[mode]
        grouped=summarize_model(rows,dims,target)
        grouped['Modeled opportunity ($)']=grouped['potential_sales_100']*mult*recovery/100
        grouped=grouped.sort_values('Modeled opportunity ($)',ascending=False).reset_index(drop=True)
        if mode=='Product × store':
            grouped['Group']=grouped[['brand','store_id','item_id']].astype(str).agg(' · '.join,axis=1)
            label_col='Group'
        else:
            label_col=dims[0]
        left,right=st.columns([1.2,1],gap='large')
        with left:
            visible_cols=dims+['sales','avg_instock','coverage_pct','model_coverage_pct','Modeled opportunity ($)']
            display_table=grouped[visible_cols].head(200).copy()
            idx=None
            event=metric_table(display_table,{'avg_instock':'availability'},
                      threshold=min_coverage,key='forecast_rankings',height=375,on_select='rerun')
            idx=row_index(event)
            download(grouped,'forecast_scenario_rankings.csv','forecast_download')
        with right:
            plot(brand_bars(grouped,label_col,'Modeled opportunity ($)',limit=8),key='forecast_rank_bars')
        st.caption('Click a row to investigate a brand, store, or product-store combination. The display shows the top 200 groups; CSV export includes all groups.')
        if len(grouped):
            picked=grouped.iloc[idx] if idx is not None and idx<len(display_table) else grouped.iloc[0]
            subset=rows
            for col in dims:
                subset=subset[subset[col].astype(str).eq(str(picked[col]))]
            with st.expander('Selected group · inventory & replenishment detail',expanded=False):
                st.write(' · '.join(f'{col}: {picked[col]}' for col in dims))
                k1,k2,k3=st.columns(3)
                k1.metric('Recorded sales',dollar(subset['sales_amt'].sum()))
                k2.metric('Observed in-stock',pct(subset['instock_pct'].mean()))
                k3.metric('Mean on-hand units',f'{subset["on_hand_qty"].mean():,.1f}' if subset['on_hand_qty'].notna().any() else '—')
                details=[]
                for col,name in [('in_pipe_qty','In pipeline'),('in_trnst_qty','In transit'),
                                 ('on_order_qty','On order'),('in_whse_qty','In warehouse')]:
                    if col in subset:
                        details.append({'Indicator':name,'Average units':subset[col].mean()})
                if details:
                    detail_frame = pd.DataFrame(details)
                    st.dataframe(detail_frame.style.format({'Average units':'{:,.0f}'}, na_rep='—'),
                                 hide_index=True,use_container_width=True)
                for col,label in [('carry_status_desc','Carry status'),('sys_repl_desc','Replenishment setting'),
                                  ('delivery_days_SYNTHETIC','Delivery cadence (synthetic)'),
                                  ('avg_delivery_time_SYNTHETIC','Delivery timing (synthetic)'),
                                  ('merchandiser_minutes_SYNTHETIC','Merchandising minutes (synthetic)')]:
                    if col in subset and subset[col].notna().any():
                        if col=='merchandiser_minutes_SYNTHETIC':
                            value=f'{subset[col].mean():.1f}'
                        else:
                            m=subset[col].astype(str).mode()
                            value=str(m.iat[0]) if len(m) else '—'
                        st.caption(f'{label}: {value}')
                st.caption('Operational indicators are directional clues, not demonstrated causes. Synthetic fields are not actual store operating measurements.')
        with st.expander('Calculation and model coverage',expanded=False):
            st.markdown('**Gross opportunity** = forecast units × max(0, target − observed in-stock) ÷ 100 × observed-price proxy. **Recovered scenario** = gross × assumed recovery rate. Annualized scenarios multiply sampled open-day dollar outputs by the open-day factor when the full period is selected. In-stock and FTPR percentages are never multiplied.')
            st.caption(f'{check["eligible"]:,} / {check["rows"]:,} model-ready rows · {check["zero_rate_positive_sales"]:,} observations with 0% availability and positive sales · {check["fallback_price"]:,} price fallbacks. These are data limitations, not confirmed lost sales.')


# ----------------------------------------------------------------------
# 4. Brand Leaderboard
# ----------------------------------------------------------------------
with views[3]:
    if active=='Brand Leaderboard':
        st.markdown('### Brand leaderboard')
        st.caption('All brands in the selected scope · sortable by each column. Rate colors reflect performance; orange highlights sales and opportunity values.')
        rows=get_model_rows(95)
        brand=summarize_model(rows,['brand'],95)
        brand=add_ftpr(brand,ftpr)
        brand['In-stock missing (%)']=100-brand['coverage_pct']
        brand['Gap to 95% (pp)']=(95-brand['avg_instock']).clip(lower=0)
        brand['Sales · estimated annual ($)']=brand['sales']*annual_factor if pd.notna(annual_factor) else np.nan
        brand['Opportunity · annualized @ 50% ($)']=brand['potential_sales_100']*annual_factor*.5 if pd.notna(annual_factor) else np.nan
        sort=st.selectbox('Sort leaderboard by',
              ['Lowest in-stock','Highest in-stock','Highest sales','Largest modeled opportunity','Lowest FTPR','Highest FTPR'],
               key='brand_sort')
        options={'Lowest in-stock':('avg_instock',True),'Highest in-stock':('avg_instock',False),
                 'Highest sales':('sales',False),'Largest modeled opportunity':('potential_sales_100',False),
                 'Lowest FTPR':('ftpr',True),'Highest FTPR':('ftpr',False)}
        metric,asc=options[sort]
        brand=brand.sort_values(metric,ascending=asc,na_position='last').reset_index(drop=True)
        top=brand[['brand','sales','avg_instock','coverage_pct','In-stock missing (%)',
                   'Gap to 95% (pp)','ftpr','ftpr_coverage_pct',
                   'Sales · estimated annual ($)','Opportunity · annualized @ 50% ($)']].copy()
        top=top.rename(columns={'brand':'Brand','sales':'Recorded sales ($)',
                   'avg_instock':'In-stock (%)','coverage_pct':'In-stock coverage (%)',
                   'ftpr':'FTPR (%)','ftpr_coverage_pct':'FTPR coverage (%)'})
        metric_table(top,{'In-stock (%)':'availability','FTPR (%)':'availability'},
                     cov_col='In-stock coverage (%)',threshold=min_coverage,
                     key='brand_full_ranking',height=590,
                     per_metric_coverage={'In-stock (%)':'In-stock coverage (%)', 'FTPR (%)':'FTPR coverage (%)'})
        download(top,'brand_leaderboard.csv','brand_full_export')
        st.caption('FTPR covers a separate six-week window. Missing in-stock data is excluded from averages. The 95% target and 50% recovery rate are illustrative, not measured performance standards.')


# ----------------------------------------------------------------------
# 5. Store x Brand Heatmap
# ----------------------------------------------------------------------
with views[4]:
    if active=='Store × Brand Heatmap':
        st.markdown('### Store × brand availability')
        st.caption('Blue indicates stronger in-stock performance; red indicates weaker performance. Gray means no reliable availability measurement.')
        if daily.empty:
            st.info('No sales observations for this selection.')
        else:
            brand_sales=summarized(daily,'brand').sort_values('sales',ascending=False)
            brand_options=brand_sales['brand'].astype(str).tolist()
            n=st.slider('Number of top-selling brands',5,min(30,len(brand_options)),
                        value=min(12,len(brand_options)),step=1,key='heat_nbrands') if len(brand_options)>=5 else len(brand_options)
            chosen=brand_options[:n]
            store_brand=summarized(daily[daily['brand'].astype(str).isin(chosen)],['store_id','brand'])
            fig,_=availability_matrix(store_brand,chosen,min_coverage)
            fig.update_layout(title=None,margin=dict(l=5,r=15,t=85,b=20))
            plot(fig,key='store_brand_heatmap')
            with st.expander('Explore a store',expanded=False):
                selection=st.selectbox('Select store',sorted(daily['store_id'].astype(str).unique()),key='inspect_store')
                selected=daily[daily['store_id'].astype(str).eq(selection)]
                group=summarized(selected,'brand')
                group['coverage_pct']=100-group['missing_instock_pct']
                group=group.sort_values('avg_instock',ascending=True,na_position='last')
                metric_table(group[['brand','sales','avg_instock','coverage_pct','products']],
                             {'avg_instock':'availability'},threshold=min_coverage,
                             key='store_inspection',height=390)
                download(group,'store_brand_availability.csv','store_brand_export')


# ----------------------------------------------------------------------
# 6. Store x Vendor Heatmap
# ----------------------------------------------------------------------
with views[5]:
    if active=='Store × Vendor Heatmap':
        st.markdown('### Store × vendor availability')
        st.caption('Compare suppliers across stores. Blue signals higher observed in-stock rates; red signals lower rates. Gray indicates missing or insufficient data.')
        if daily.empty or 'vendor' not in daily.columns:
            st.info('No vendor-level sales observations for the selected filters.')
        else:
            vendor_totals=summarized(daily,'vendor').sort_values('sales',ascending=False)
            vendors=vendor_totals['vendor'].dropna().astype(str).tolist()
            if not vendors:
                st.info('No vendors are available for the selected filters.')
            else:
                # There are 12 vendors in the supplied case; show all by default.
                matrix_data=summarized(daily,['store_id','vendor'])
                fig,_=availability_matrix(matrix_data,vendors,min_coverage,dimension='vendor')
                fig.update_layout(title=None,margin=dict(l=5,r=15,t=150,b=20))
                fig.update_xaxes(tickangle=-50,tickfont=dict(size=10))
                plot(fig,key='store_vendor_heatmap')
                st.caption(f'{len(vendors):,} vendors across {daily["store_id"].nunique():,} stores · vendors ordered by recorded sales. In-stock rates are unweighted averages of available observations.')
                with st.expander('Explore vendor performance',expanded=False):
                    mode=st.segmented_control('Compare by',options=['Store','Vendor'],
                                              default='Store',key='vendor_drill_mode') or 'Store'
                    if mode=='Store':
                        selected=st.selectbox('Select store',sorted(daily['store_id'].astype(str).unique()),
                                              key='inspect_vendor_store')
                        subset=daily[daily['store_id'].astype(str).eq(selected)]
                        group=summarized(subset,'vendor')
                        label='vendor'
                    else:
                        selected=st.selectbox('Select vendor',vendors,key='inspect_specific_vendor')
                        subset=daily[daily['vendor'].astype(str).eq(selected)]
                        group=summarized(subset,'store_id')
                        label='store_id'
                    group['coverage_pct']=100-group['missing_instock_pct']
                    group=group.sort_values('avg_instock',ascending=True,na_position='last')
                    metric_table(group[[label,'sales','avg_instock','coverage_pct','products']],
                                 {'avg_instock':'availability'},threshold=min_coverage,
                                 key='vendor_drill_table',height=400)
                    download(group,'store_vendor_availability.csv','vendor_store_export')
                    st.caption('Differences may reflect product assortment and demand mix, not just supplier execution.')


# ----------------------------------------------------------------------
# 7. Vendor Leaderboard
# ----------------------------------------------------------------------
with views[6]:
    if active=='Vendor Leaderboard':
        st.markdown('### Vendor leaderboard')
        st.caption('Compare all vendors in the selected scope. Sort by performance, sales, fulfillment, or modeled opportunity.')
        if daily.empty:
            st.info('No sales observations match these filters.')
        else:
            rows=get_model_rows(95)
            vendor=summarize_model(rows,['vendor'],95)
            # FTPR is a six-week, store-item summary. Aggregate at vendor
            # grain first; do not join it directly to sampled daily rows.
            if ftpr.empty:
                vendor['ftpr']=np.nan
                vendor['ftpr_coverage_pct']=np.nan
            else:
                fulfillment=ftpr_summary(ftpr,'vendor')
                vendor=vendor.merge(
                    fulfillment[['vendor','ftpr','ftpr_coverage_pct']],
                    on='vendor',how='left',validate='one_to_one',sort=False,
                )
            vendor['In-stock missing (%)']=100-vendor['coverage_pct']
            vendor['Gap to 95% (pp)']=(95-vendor['avg_instock']).clip(lower=0)
            vendor['Sales · estimated annual ($)']=(
                vendor['sales']*annual_factor if pd.notna(annual_factor) else np.nan
            )
            vendor['Opportunity · annualized @ 50% ($)']=(
                vendor['potential_sales_100']*annual_factor*.5
                if pd.notna(annual_factor) else np.nan
            )
            sorting=st.selectbox('Sort leaderboard by',
                ['Lowest in-stock','Highest in-stock','Highest sales',
                 'Largest modeled opportunity','Lowest FTPR','Highest FTPR'],
                key='vendor_leaderboard_sort')
            modes={
                'Lowest in-stock':('avg_instock',True),
                'Highest in-stock':('avg_instock',False),
                'Highest sales':('sales',False),
                'Largest modeled opportunity':('potential_sales_100',False),
                'Lowest FTPR':('ftpr',True),
                'Highest FTPR':('ftpr',False),
            }
            by,ascending=modes[sorting]
            vendor=vendor.sort_values(by,ascending=ascending,na_position='last').reset_index(drop=True)
            table=vendor[['vendor','sales','avg_instock','coverage_pct',
                         'In-stock missing (%)','Gap to 95% (pp)','ftpr',
                         'ftpr_coverage_pct','Sales · estimated annual ($)',
                         'Opportunity · annualized @ 50% ($)']].copy()
            table=table.rename(columns={
                'vendor':'Vendor','sales':'Recorded sales ($)',
                'avg_instock':'In-stock (%)',
                'coverage_pct':'In-stock coverage (%)',
                'ftpr':'FTPR (%)','ftpr_coverage_pct':'FTPR coverage (%)',
            })
            metric_table(table,{'In-stock (%)':'availability','FTPR (%)':'availability'},
                cov_col='In-stock coverage (%)',threshold=min_coverage,
                key='vendor_full_ranking',height=590,
                per_metric_coverage={
                    'In-stock (%)':'In-stock coverage (%)',
                    'FTPR (%)':'FTPR coverage (%)',
                })
            download(table,'vendor_leaderboard.csv','vendor_full_export')
            st.caption('In-stock uses the selected Thursday sales dates. FTPR uses its separate six-week window. '
                       'Annualized estimates require the full date range; the 95% target and 50% recovery '
                       'assumption are illustrative, not confirmed lost sales.')

# ----------------------------------------------------------------------
# 8. FTPR
# ----------------------------------------------------------------------
with views[7]:
    if active=='FTPR':
        st.markdown('### First-time pick performance')
        if ftpr.empty:
            st.info('No fulfillment records match these filters.')
        else:
            period_start=ftpr['ftpr_window_start'].min(); period_end=ftpr['ftpr_window_end'].max()
            st.caption(f'Online order-picking performance · {period_start:%b %d}–{period_end:%b %d, %Y}. The date filter for daily sales does not alter FTPR rates.')
            a,b,c,d=st.columns(4,gap='medium')
            a.metric('Average FTPR',pct(ftpr['ftpr_pct_display'].mean()))
            b.metric('Pre-substitution pick',pct(ftpr['presub_pick_rate_pct_display'].mean()))
            c.metric('Nil-pick rate',pct(ftpr['nil_pick_rate_pct_display'].mean()))
            d.metric('Store-item records',f'{len(ftpr):,}')
            brand=ftpr_summary(ftpr,'brand')
            brand['coverage_pct']=brand['ftpr_coverage_pct']
            rank=brand.sort_values('ftpr',ascending=True,na_position='last')
            left,right=st.columns([1,1.25],gap='large')
            with left:
                section_title('Brands with lowest FTPR')
                clean=rank[rank['ftpr_coverage_pct']>=min_coverage]
                if len(clean):
                    plot(brand_bars(clean,'brand','ftpr',color='performance',limit=12,
                                    order='smallest',units='%',height=500),key='ftpr_brands')
                else: st.info('No brands meet the current data-coverage requirement.')
            with right:
                section_title('Brand-level fulfillment')
                shown=rank[['brand','ftpr','nil','presub','ftpr_coverage_pct','pairs','orders']].rename(columns={
                    'brand':'Brand','ftpr':'FTPR (%)','nil':'Nil-pick (%)','presub':'Pre-sub (%)',
                    'ftpr_coverage_pct':'FTPR coverage (%)','pairs':'Store-item records','orders':'Order units'})
                metric_table(shown,{'FTPR (%)':'availability','Nil-pick (%)':'nil'},
                             cov_col='FTPR coverage (%)',threshold=min_coverage,
                             key='ftpr_detail',height=520)
                download(shown,'ftpr_brand_summary.csv','ftpr_export')
            with st.expander('Compare fulfillment with physical availability',expanded=False):
                aligned,_,_,_=align_ftpr(scope_daily,ftpr)
                compare=aligned.groupby('brand',observed=True).agg(
                    ftpr=('ftpr_pct_display','mean'),availability=('window_instock','mean'),
                    products=('item_id','size')).reset_index().dropna(subset=['ftpr','availability'])
                fig=go.Figure(go.Scatter(x=compare['availability'],y=compare['ftpr'],mode='markers',
                    marker=dict(color=[metric_color(x) for x in compare['ftpr']],size=11,
                                line=dict(color='#FFFFFF',width=1)),
                    text=compare['brand'].astype(str),
                    hovertemplate='%{text}<br>Same-window in-stock: %{x:.1f}%<br>FTPR: %{y:.1f}%<extra></extra>'))
                fig.add_hline(y=95,line_dash='dot',line_color=BURNT,opacity=.6)
                fig.update_xaxes(title='In-stock availability during FTPR window (%)',range=[0,102],ticksuffix='%',tickformat='.1f')
                fig.update_yaxes(title='Reported FTPR (%)',range=[0,102],ticksuffix='%',tickformat='.1f')
                plot(simple_plotly(fig,390),key='ftpr_vs_instock')
                st.caption('Each dot is a brand. Different denominators and product mixes can affect correlations; this does not establish causation.')


# ----------------------------------------------------------------------
# Compact cross-page appendix: not another navigation tab
# ----------------------------------------------------------------------
with st.expander('Appendix · definitions, assumptions & data quality',expanded=False):
    st.markdown('''**Observed vs. estimated:** Actual `sales_amt` values are one Thursday observation per week, not weekly totals. Estimated annual sales use 50 sampled open Thursdays × (363 assumed open days ÷ 50). No percentage service-level rate is annualized. Date-filtered subsets are not annualized.

**In-stock / FTPR:** Average rates are unweighted across eligible observations. Gray means missing measurements or below the selected coverage screen. FTPR spans a separate six-week window; nil-pick uses a reversed color scale (lower is better).

**Historical-sales benchmark:** For each store-item, compare below-95% observations to at least eight ≥95%-in-stock observations at that same store-item. Exclude holiday closure dates and 0%-in-stock observations with positive sales from the historical model. Offset positive and negative deviations within a store-item before retaining its positive net shortfall.

**Forecast opportunity:** Forecast units × percentage-point shortfall to selected target × estimated item selling price × assumed recovery. This is an illustrative scenario; it assumes forecasts approximate unmet demand and ignores substitution, seasonal demand differences and causal identification.

**Dataset notes:** The files have fictional aliases and perturbed values. The delivery and merchandising fields marked `SYNTHETIC` are illustrative. No metric here should be interpreted as confirmed Walmart financial results or an approved operating target.''')
    st.caption(f'File coverage: {len(full_daily):,} daily observations · {len(full_ftpr):,} FTPR product-store records · in-stock missing: {100*full_daily["instock_pct"].isna().mean():.1f}%')
    diag=mismatch_stats(full_ftpr)
    if diag:
        st.caption(f'FTPR rate/count mismatch >1 percentage point: {diag["pct_off_gt_1pp"]:.1f}% of {diag["n"]:,} records with a valid denominator.')
    st.caption('Upload handling: data is supplied each session and processed on the hosted Streamlit server. No case data is packaged with the code; hosting approval and access controls are still required.')
