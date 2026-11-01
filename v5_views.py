"""New V5 dashboard views. Only analytical outputs; no file persistence."""
from __future__ import annotations
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from visuals import BLUE,GOLD,GRAY,NAVY,RED,TEAL,metric_color,style_plot,style_ratings,tinted
from opportunity import summarize_model,add_ftpr,model_check


def money(x):
    return f'${x:,.0f}' if pd.notna(x) else '—'


def pct(x):
    return f'{x:.1f}%' if pd.notna(x) else '—'


def download_df(df,name,key):
    st.download_button('↓ Export full filtered results',data=df.to_csv(index=False).encode('utf-8'),
                       file_name=name,mime='text/csv',key=key,
                       help='Downloaded case data may be restricted. Handle securely.')


def color_table(df, metrics, coverage='coverage_pct', mincov=0, **kwargs):
    styled=style_ratings(df,metrics,coverage_col=coverage,
                         min_coverage=mincov)
    return st.dataframe(styled,hide_index=True,use_container_width=True,**kwargs)


def select_clicked(event, table):
    if event is None: return None
    try:
        indices=event.selection.rows
        return table.iloc[indices[0]] if len(indices) else None
    except (AttributeError,IndexError,KeyError):
        return None


def revenue_bars(frame,label='brand', n=16, title='Modeled opportunity by brand'):
    s=frame.sort_values('opportunity_at_recovery',ascending=False).head(n).iloc[::-1]
    fig=go.Figure(go.Bar(x=s['opportunity_at_recovery'],y=s[label].astype(str),orientation='h',
        marker=dict(color=[metric_color(v) if pd.notna(v) else GRAY for v in s['avg_instock']],
                    line=dict(color='white',width=.6)),
        customdata=np.stack([s['coverage_pct'],s['model_coverage_pct'],s['avg_instock']],axis=1),
        hovertemplate='<b>%{y}</b><br>Modeled revenue: $%{x:,.0f}'
                      '<br>Observed in-stock: %{customdata[2]:.1f}%'
                      '<br>Availability coverage: %{customdata[0]:.1f}%'
                      '<br>Model-eligible observations: %{customdata[1]:.1f}%<extra></extra>'))
    fig.update_layout(title=title)
    fig.update_xaxes(title='Scenario incremental sales on sampled observations ($)',tickprefix='$')
    fig.update_yaxes(title='',automargin=True)
    return style_plot(fig,max(390,min(740,110+31*len(s))))


def _leaderboard(rows,ftpr,target,recovery):
    board=add_ftpr(summarize_model(rows,['brand'],target),ftpr)
    board['opportunity_at_recovery']=board['potential_sales_100']*recovery/100
    return board


def leaderboard_view(rows, ftpr, target, recovery, min_coverage):
    st.subheader('Complete brand performance leaderboard')
    st.caption('All brands represented in the filtered daily file; sort any column by clicking its header. FTPR always represents its separate six-week window, unaffected by the sampled-date filter.')
    if rows.empty:
        st.info('No daily sales rows match the selected filters.'); return
    board=_leaderboard(rows,ftpr,target,recovery)
    a,b,c,d=st.columns(4)
    a.metric('Brands in view',f'{len(board):,}')
    b.metric('Below target (valid averages)',f'{((board.avg_instock<target)&board.avg_instock.notna()).sum():,}')
    c.metric('Brands with unmeasured availability',f'{board.avg_instock.isna().sum():,}')
    d.metric('Total modeled opportunity',money(board['opportunity_at_recovery'].sum()))

    opt={'Lowest in-stock first':('avg_instock',True),
         'Highest in-stock first':('avg_instock',False),
         'Largest sales':('sales',False),
         'Largest modeled opportunity':('opportunity_at_recovery',False),
         'Lowest reported FTPR':('ftpr',True),
         'Largest gap to target':('gap_to_target_pp',False)}
    order=st.selectbox('Initial ranking order',list(opt.keys()),key='v5_brand_order')
    sort_col,asc=opt[order]
    board=board.sort_values(sort_col,ascending=asc,na_position='last').reset_index(drop=True)
    labels={'brand':'Brand','sales':'Sampled sales ($)','avg_instock':'In-stock (%)',
            'demand_weighted_instock':'Demand-weighted in-stock (%)',
            'coverage_pct':'Availability coverage (%)','gap_to_target_pp':'Gap to target (pp)',
            'ftpr':'Reported FTPR (%)','ftpr_coverage_pct':'FTPR coverage (%)',
            'opportunity_at_recovery':'Modeled opportunity ($)',
            'model_coverage_pct':'Model-eligible rows (%)','items':'SKUs','stores':'Stores',
            'records':'Sampled records','ftpr_pairs':'FTPR store-item pairs'}
    cols=[x for x in labels if x in board.columns]
    shown=board[cols].rename(columns=labels).copy()
    styler=style_ratings(shown,{'In-stock (%)':'availability','Demand-weighted in-stock (%)':'availability'},
                         coverage_col='Availability coverage (%)',min_coverage=min_coverage)
    if 'Reported FTPR (%)' in shown and 'FTPR coverage (%)' in shown:
        cov=shown['FTPR coverage (%)'].reset_index(drop=True)
        styler=styler.apply(lambda vals: [
            f'background-color: {tinted(metric_color(val,"ftpr",cov.iloc[j],min_coverage))}; color: #1B2E46'
            for j,val in enumerate(vals)],axis=0,subset=['Reported FTPR (%)'])
    formats={'Sampled sales ($)':'${:,.0f}', 'In-stock (%)':'{:.1f}%',
             'Demand-weighted in-stock (%)':'{:.1f}%', 'Availability coverage (%)':'{:.1f}%',
             'Gap to target (pp)':'{:.1f}', 'Reported FTPR (%)':'{:.1f}%',
             'FTPR coverage (%)':'{:.1f}%', 'Modeled opportunity ($)':'${:,.0f}',
             'Model-eligible rows (%)':'{:.1f}%'}
    styler=styler.format({k:v for k,v in formats.items() if k in shown},na_rep='—')
    evt=st.dataframe(styler,hide_index=True,use_container_width=True,
                     on_select='rerun',selection_mode='single-row',key='v5_brand_table',height=510)
    st.caption('Gray/missing rates are not zero. Reported FTPR is an unweighted average of store-item reported rates. The modeled opportunity is a sensitivity scenario, not audited lost sales.')
    download_df(board,'v5_full_brand_leaderboard.csv','v5_brand_export')
    st.markdown('#### Selected brand drilldown')
    click=select_clicked(evt,board)
    options=board['brand'].astype(str).tolist()
    if click is not None:
        choice=str(click['brand'])
        st.caption(f'Selected from the leaderboard: **{choice}**. Clear the table row selection to use the dropdown.')
    else:
        choice=st.selectbox('Explore a brand (or click a leaderboard row)',options,
                            key='v5_brand_drill')
    selected=rows[rows['brand'].astype(str).eq(choice)]
    by_store=summarize_model(selected,['store_id'],target)
    by_store['opportunity_at_recovery']=by_store['potential_sales_100']*recovery/100
    lef,rgt=st.columns([1.1,1],gap='large')
    with lef:
        st.plotly_chart(revenue_bars(by_store,'store_id',min(20,len(by_store)),
                      f'{choice} · highest store opportunities'),use_container_width=True)
    with rgt:
        store_table=by_store[['store_id','sales','avg_instock','coverage_pct','model_coverage_pct',
                               'gap_to_target_pp','opportunity_at_recovery']].sort_values('opportunity_at_recovery',ascending=False)
        color_table(store_table,{'avg_instock':'availability'},mincov=min_coverage,height=455)
    st.caption('Brand rates use row averages across the currently selected categories and dates. Demand-weighted rates use positive forecast units as weights; both can differ due to assortment and coverage.')


def simulator_view(rows,ftpr,target,recovery,min_coverage):
    st.subheader(f'Revenue recovery simulator · {target}% target')
    st.caption('Exploratory product × store × sampled-date scenario. **Not actual lost sales**; not an annualized estimate. Model target and base recovery are adjustable in the sidebar.')
    if rows.empty:
        st.info('No rows match the filters.');return
    low,high=st.columns(2)
    conservative=low.slider('Conservative recovery (%)',0,100,25,5,key='v5_cons_recovery')
    optimistic=high.slider('Optimistic recovery (%)',0,100,75,5,key='v5_opt_recovery')
    if conservative>recovery or optimistic<recovery:
        st.warning('Set conservative ≤ base recovery ≤ optimistic to preserve the scenario order. All values shown use the selected assumptions.')
    check=model_check(rows)
    base_dollars=check['dollar_full_recovery']
    a,b,c,d=st.columns(4)
    a.metric('Conservative',money(base_dollars*conservative/100))
    b.metric('Base scenario',money(base_dollars*recovery/100))
    c.metric('Optimistic',money(base_dollars*optimistic/100))
    d.metric('Model-eligible rows',pct(check['eligible_pct']))
    st.markdown('#### Exact calculation')
    st.latex(r'\text{Scenario revenue} = \sum_{s,i,t} \underbrace{\text{Forecast units}_{sit}}_{\text{unit demand proxy}} \times \underbrace{\max(0, \frac{T - A_{sit}}{100})}_{\text{availability gap}} \times \underbrace{\widehat{P}_{si}}_{\text{estimated unit price}} \times \underbrace{r}_{\text{recovery assumption}}')
    st.caption('T = selected target %; A = observed in-stock %; price = positive sales ÷ positive units, first by store-item and then item-wide fallback. Rows with missing/invalid availability, demand or price contribute $0 to the *reported scenario* (they are excluded, not assumed to have zero actual loss).')
    brand=_leaderboard(rows,ftpr,target,recovery)
    st.plotly_chart(revenue_bars(brand,'brand',min(20,len(brand)),'Brand opportunities at base recovery'),use_container_width=True)
    st.markdown('#### Estimated scenario contribution by brand')
    screen=brand[['brand','sales','avg_instock','coverage_pct','model_coverage_pct','potential_sales_100']].copy()
    for name,r in [('Conservative ($)',conservative),('Base ($)',recovery),('Optimistic ($)',optimistic)]:
        screen[name]=screen['potential_sales_100']*r/100
    screen=screen.sort_values('Base ($)',ascending=False)
    color_table(screen.drop(columns=['potential_sales_100']),{'avg_instock':'availability'},mincov=min_coverage,height=425)
    download_df(screen,'v5_revenue_scenarios.csv','v5_scenario_export')
    with st.expander('How to interpret / audit the model',expanded=True):
        st.markdown(f'''- **{check['rows']:,}** sampled rows considered; **{check['eligible']:,}** ({check['eligible_pct']:.1f}%) have sufficient fields for estimation. The rest are excluded from dollar estimates.
- **{check['missing_availability']:,}** rows lack availability; **{check['missing_forecast']:,}** rows lack forecast demand; **{check['no_price']:,}** rows lack an estimated positive selling price. Counts can overlap.
- **{check['zero_rate_positive_sales']:,}** rows show positive sales despite 0% recorded in-stock, a measurement inconsistency worth investigating.
- **{check['fallback_price']:,}** eligible rows use the item-wide price fallback rather than a store-item-specific historical selling price.
- 95% is a user-selected **what-if target**, not a confirmed Walmart KPI. Recovery rates are user assumptions, not measured conversions.
- Forecast demand's meaning and unbiasedness **must be validated**. Buying substitution, product availability during only part of a day, stock records, and forecast error are not identified. No multiplication by 365 or 52 is performed.
''')


def _pareto(fig_data, label):
    ordered=fig_data.sort_values('potential_sales_100',ascending=False).copy()
    value=ordered['potential_sales_100'].clip(lower=0)
    total=value.sum()
    ordered['cum_pct']=100*value.cumsum()/total if total>0 else 0
    top=ordered.head(25)
    fig=go.Figure()
    fig.add_bar(x=top[label].astype(str),y=top['potential_sales_100'],name='Modeled $ (100% recovery)',marker_color=BLUE)
    fig.add_scatter(x=top[label].astype(str),y=top['cum_pct'],name='Cumulative share',mode='lines+markers',yaxis='y2',line=dict(color=GOLD,width=3))
    fig.update_layout(title='Top 25 · opportunity Pareto (full-recovery model basis)',
                      yaxis=dict(title='Scenario amount ($)',tickprefix='$'),
                      yaxis2=dict(title='Cumulative share (%)',overlaying='y',side='right',range=[0,105],ticksuffix='%'),
                      xaxis=dict(title='',tickangle=-50),legend=dict(orientation='h',y=-.4))
    return style_plot(fig,550),ordered


def opportunity_view(rows,ftpr,target,recovery,min_coverage):
    st.subheader('Highest-opportunity brands, stores and products')
    st.caption('One-click investigation: select a row, then inspect inventory/replenishment clues for that exact product-store combination. Amounts are modeled scenarios, not confirmed lost sales.')
    if rows.empty:
        st.info('No rows match your filters.');return
    left,middle,right=st.columns(3)
    granularity=left.selectbox('Rank opportunities by',
        ['Brand × store × product','Brand × store','Store','Product','Brand'],key='v5_opp_group')
    min_obs=middle.number_input('Minimum observations per group',min_value=1,max_value=200,value=2,step=1,key='v5_min_obs')
    min_model_coverage=right.slider('Minimum model-ready row coverage (%)',0,100,35,5,key='v5_model_c')
    dims={'Brand × store × product':['brand','store_id','item_id'],
          'Brand × store':['brand','store_id'],
          'Store':['store_id'],
          'Product':['brand','item_id'],
          'Brand':['brand']}[granularity]
    out=summarize_model(rows,dims,target)
    out['opportunity_at_recovery']=out['potential_sales_100']*recovery/100
    out=out[(out['records']>=min_obs)&(out['model_coverage_pct']>=min_model_coverage)&out['potential_sales_100'].gt(0)].copy()
    if out.empty:
        st.info('No positive modeled opportunities meet the filters. Reduce the minimum coverage or row requirement.');return
    out['label']=out[dims].astype(str).agg(' · '.join,axis=1)
    out=out.sort_values('potential_sales_100',ascending=False).reset_index(drop=True)
    opportunity_total=out['potential_sales_100'].sum()
    pct10=100*out['potential_sales_100'].head(10).sum()/opportunity_total if opportunity_total else 0
    a,b,c=st.columns(3)
    a.metric('Qualifying groups',f'{len(out):,}')
    b.metric('Base scenario · qualifying groups',money(opportunity_total*recovery/100))
    c.metric('Top 10 share',pct(pct10))
    fig,ordered=_pareto(out,'label')
    st.plotly_chart(fig,use_container_width=True)
    view=out[dims+['sales','avg_instock','coverage_pct','model_coverage_pct','gap_to_target_pp',
                    'opportunity_at_recovery','records','potential_units_100']].copy()
    st.markdown('#### Click a row to investigate')
    disp=view.head(600).copy()
    event=color_table(disp,{'avg_instock':'availability'},mincov=min_coverage,
                      on_select='rerun',selection_mode='single-row',key='v5_opportunities_click',height=430)
    if len(out)>600:
        st.caption('Top 600 groups are interactive. Download the full filtered ranking below.')
    download_df(view,'v5_ranked_opportunity_groups.csv','v5_opportunities_export')
    selected=select_clicked(event,disp)
    if selected is None:
        selected=disp.iloc[0]
    st.markdown('#### Operational diagnostic — selected group')
    drill=rows
    for d in dims:
        drill=drill[drill[d].astype(str).eq(str(selected[d]))]
    diag_controls(drill,ftpr,selected,dims,target,recovery)


def _mode_string(v):
    v=v.dropna().astype(str)
    if not len(v): return '—'
    m=v.mode()
    return str(m.iat[0]) if len(m) else '—'


def diag_controls(drill,ftpr,selected,dims,target,recovery):
    if drill.empty:
        st.info('No records match this drilldown.');return
    st.caption('Selected: '+'  ·  '.join(f'{d} = {selected[d]}' for d in dims))
    a,b,c,d=st.columns(4)
    a.metric('Sampled sales',money(drill['sales_amt'].sum()))
    b.metric('Average in-stock',pct(drill['instock_pct'].mean()))
    c.metric('Rows with zero/negative on-hand',pct(100*(drill['on_hand_qty'].le(0)).sum()/drill['on_hand_qty'].notna().sum()) if drill['on_hand_qty'].notna().any() else '—')
    d.metric('Base modeled opportunity',money(drill['potential_sales_100'].sum()*recovery/100))
    st.markdown('##### Availability and on-hand inventory across sampled dates')
    series=drill.groupby('date',observed=True).agg(
        in_stock=('instock_pct','mean'),on_hand=('on_hand_qty','mean'),
        sales=('sales_amt','sum'),forecast=('fcst_dmand_each_qty','sum')).reset_index().sort_values('date')
    fig=go.Figure()
    fig.add_scatter(x=series['date'],y=series['in_stock'],name='In-stock (%)',mode='lines+markers',
                    line=dict(color=TEAL,width=2),marker=dict(color=[metric_color(x) for x in series['in_stock']],size=8))
    fig.add_scatter(x=series['date'],y=series['on_hand'],name='On hand (avg units)',mode='lines+markers',
                    yaxis='y2',line=dict(color=GOLD,width=2))
    fig.update_layout(title='Inventory availability and on-hand units (two axes)',
          yaxis=dict(title='Observed in-stock (%)',range=[0,102]),
          yaxis2=dict(title='On-hand units',overlaying='y',side='right'),
          legend=dict(orientation='h',y=-.25))
    st.plotly_chart(style_plot(fig,415),use_container_width=True)
    st.markdown('##### Inventory and simulated operational signals')
    metrics=[]
    for col,label in [('on_hand_qty','On-hand'),('in_pipe_qty','In pipeline'),
                      ('on_order_qty','On order'),('in_trnst_qty','In transit'),
                      ('in_whse_qty','In warehouse')]:
        if col in drill:
            metrics.append({'Indicator':label,'Mean units':drill[col].mean(),
                            'Median units':drill[col].median(),
                            'Missing (%)':100*drill[col].isna().mean()})
    if metrics:
        st.dataframe(pd.DataFrame(metrics),hide_index=True,use_container_width=True)
    operation_cols=['carry_status_desc','sys_repl_desc','delivery_days_SYNTHETIC',
                    'avg_delivery_time_SYNTHETIC','merchandiser_minutes_SYNTHETIC']
    attrs=[]
    for c in operation_cols:
        if c in drill:
            val=(f'{drill[c].mean():.1f} minutes' if c=='merchandiser_minutes_SYNTHETIC' and drill[c].notna().any()
                 else _mode_string(drill[c]))
            attrs.append({'Indicator':c,'Observed / most common value':val,
                          'Missing (%)':100*drill[c].isna().mean()})
    if attrs:
        st.dataframe(pd.DataFrame(attrs),hide_index=True,use_container_width=True)
    if {'store_id','item_id'}.issubset(dims) and not ftpr.empty:
        store_id=str(selected['store_id']); item_id=str(selected['item_id'])
        pair=ftpr[ftpr['store_id'].astype(str).eq(store_id) & ftpr['item_id'].astype(str).eq(item_id)]
        if len(pair):
            p=pair.iloc[0]
            st.info(f"Same-window FTPR snapshot for this store-item: **{pct(p.get('ftpr_pct_display'))}** reported FTPR · **{pct(p.get('nil_pick_rate_pct_display'))}** reported nil-pick · **{p.get('order_qty',np.nan):,.0f}** order units. Rates cover the FTPR six-week window, not the full sampled-date trend.")
        else:
            st.caption('No FTPR record matched this selected store-item.')
    elif not ftpr.empty:
        st.caption('For a precise FTPR pairing, switch the ranking grain to Brand × store × product and select a store-item row.')
    st.warning('Diagnostic signals are correlations and descriptive snapshots—not proven causes. Delivery schedules, times, and merchandising minutes are **synthetic**. Inventory fields can reflect measurement and timing artifacts. Avoid claiming a specific intervention will recover the modeled dollars.')
