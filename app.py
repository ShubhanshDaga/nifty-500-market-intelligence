"""Run with streamlit run app.py."""
import pandas as pd
import streamlit as st
from research import clean, flows, rotation, regression, study, garch, backtest, screen, HERE, EVENTS, SECTORS

st.set_page_config(page_title='Nifty 500 | Market intelligence',layout='wide')
st.title('Nifty 500  /  Market intelligence')
st.caption('Do institutional flows, India VIX and sector rotation predict Nifty 50 returns?')
upload=st.sidebar.file_uploader('Replace the pilot with daily observations',type='csv')
st.sidebar.download_button('Download input template', (HERE/'pilot.csv').read_bytes(),'pilot.csv')
try:
    x=clean(upload if upload else HERE/'pilot.csv')
except Exception as exc:
    st.error(str(exc)); st.stop()
st.sidebar.info('User-supplied observations' if upload else 'Historical pilot • Nifty 50 benchmark • five sectors. Constituent screening requires separate files.')
st.sidebar.caption('Net flows in INR crore. Empty fields are unavailable. All return calculations use trading observations.')
st.caption(f'{x.index.min():%d %b %Y} – {x.index.max():%d %b %Y}  |  {len(x)} closes  |  {x.vix.count()} VIX observations  |  {x.review.sum()} large moves flagged (>8%)')
overview,flow,sector,test=st.tabs(['Market overview','Flows','Sectors','Backtest'])
with overview:
    a,b,c=st.columns(3)
    a.metric('Nifty 50',f'{x.nifty.iloc[-1]:,.2f}',f'{x.ret.iloc[-1]:.2%}')
    b.metric('20-session annual volatility',f'{x.vol20.iloc[-1]:.1%}' if pd.notna(x.vol20.iloc[-1]) else 'Unavailable')
    c.metric('India VIX',f'{x.vix.iloc[-1]:.2f}' if pd.notna(x.vix.iloc[-1]) else 'Unavailable')
    st.line_chart(x.nifty,color='#0d9488')
    st.subheader('Next-session return by VIX regime')
    st.caption('Low below 15, medium 15 to below 20, high 20 or above. Returns in decimals.')
    st.dataframe(x.ret.shift(-1).groupby(x.regime,observed=False).agg(['count','mean','std']))
    if st.button('Fit GARCH(1,1)'):
        sigma=garch(x)
        st.write(f'Next-session fitted volatility {sigma:.2%}' if sigma is not None else 'Requires 250+ varying returns and a converged fit.')
    events=st.file_uploader('Event calendar CSV (date,event) for budgets, RBI, elections or earnings',type='csv')
    try:
        ev=pd.read_csv(events)[['date','event']].values.tolist() if events else EVENTS
        st.caption('Raw returns from the previous close. Only exact session matches are shown. Use first affected session for after-hours events.')
        st.dataframe(study(x,ev))
    except Exception as exc: st.warning(str(exc))
with flow:
    st.bar_chart(x[['fii','dii']],stack=False,color=['#375aa5','#de8043'])
    st.dataframe(flows(x))
    st.caption('Horizons in sessions. Pearson p-values assume independent pairs. Five-day windows overlap, so that p-value is omitted.')
    st.subheader('Forecast diagnostics')
    st.dataframe(pd.DataFrame({k:regression(x,h,e) for k,h,e in [('Next session',1,False),('Five sessions',5,False),('With VIX change and breadth',1,True)]}).T)
    st.caption('Fit and holdout show R². The last 30% is compared with the training mean. Flows enter per ₹1,000 crore. Negative holdout R² means the baseline had lower squared error.')
with sector:
    try:
        corr,rel,share=rotation(x)
        st.subheader(f'First principal component explains {share:.1%} of standardized sector variance')
        st.bar_chart(rel['vs Nifty'],horizontal=True,color='#0d9488')
        st.dataframe(rel)
        st.caption('Daily return correlations • darker cells indicate stronger positive relationships')
        st.dataframe(corr.style.map(lambda v:f'background-color:rgba(14,148,136,{(v+1)*.38})').format('{:.2f}'))
    except ValueError as exc: st.warning(str(exc))
    st.subheader('Point-in-time stock screener')
    st.caption('Provide adjusted closes, dated financials and membership intervals. See README for columns.')
    files=[st.file_uploader(label,type='csv') for label in ['Stock prices','Fundamentals','Membership']]
    if all(files):
        try:
            prices=pd.read_csv(files[0],parse_dates=['date']).pivot(index='date',columns='symbol',values='close')
            f=pd.read_csv(files[1],parse_dates=['available_on'])
            m=pd.read_csv(files[2],parse_dates=['valid_from','valid_until'])
            st.dataframe(screen(prices,f,m,x.index[-1]))
        except Exception as exc: st.warning(str(exc))
with test:
    st.subheader('Positive FII flow and falling VIX')
    a,b,c=st.columns(3)
    threshold=a.slider('FII threshold (₹ crore)',-5000,10000,0,250)
    fee=b.slider('Friction per side (bp)',0,25,3)
    stt=c.slider('Illustrative sale STT (bp)',0,25,1)
    st.caption('Signal at close t, execute at t+1 close. Cash earns zero. Both series pay entry and terminal sale costs. Assumptions are configurable.')
    try:
        nav,metrics,p=backtest(x,threshold,fee,stt)
        st.line_chart(nav[['Rule','Hold']])
        st.dataframe(metrics)
        st.write(f'Paired mean difference, Newey–West p = {p:.3f}')
        st.caption('Win days include flat days in the denominator. CAGR needs 252 days, annualized Sharpe needs 30. Small-sample p-values are exploratory. Changing settings is in-sample tuning.')
        st.download_button('Download equity curves',nav.to_csv(),'curves.csv')
    except ValueError as exc: st.warning(str(exc))
st.caption('Research only. Historical performance does not predict future returns.')
