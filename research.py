"""Reproducible close-to-close research. Returns are fractions. Flows are INR crore."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm, pearsonr

SECTORS = ['Bank','IT','FMCG','Auto','Pharma']
HERE = Path(__file__).resolve().parent

def clean(source=HERE/'pilot.csv'):
    x = pd.read_csv(source, parse_dates=['date']).set_index('date').sort_index()
    if not isinstance(x.index,pd.DatetimeIndex) or x.index.has_duplicates or x.index.hasnans:
        raise ValueError('Dates must be valid and unique')
    x = x[['nifty','fii','dii','vix',*SECTORS]].apply(pd.to_numeric)
    if len(x)<10 or x.nifty.isna().any() or np.isinf(x).any().any() or (x[['nifty','vix',*SECTORS]]<=0).any().any():
        raise ValueError('Need 10+ rows with positive closes and finite observations')
    x['ret'] = x.nifty.pct_change(fill_method=None)
    x['review'] = x.ret.abs() > .08
    x['vol20'] = x.ret.rolling(20).std()*np.sqrt(252)
    x['regime'] = pd.cut(x.vix,[0,15,20,np.inf],labels=['Low','Medium','High'],right=False)
    return x

def flows(x):
    rows=[]
    for k in [0,1,5]:
        target=x.nifty.shift(-k)/x.nifty-1 if k else x.ret
        z=x[['fii','dii']].assign(y=target).dropna()
        if len(z)<6 or z.nunique().min()<2:
            continue
        for f in ['fii','dii']:
            r,p=pearsonr(z[f],z.y)
            rows.append([f.upper(),k,len(z),r,p if k<5 else np.nan,z.loc[z[f]<0,'y'].mean()])
    return pd.DataFrame(rows,columns=['Investor','Horizon','N','r','IID p','Mean after selling'])

def regression(x,h=1,extended=False):
    # Embargo h observations so no training label reaches the holdout.
    z=x[['fii','dii']]/1000
    if extended:
        z=z.assign(vix_change=x.vix.diff(),breadth=x[SECTORS].pct_change(fill_method=None)
                   .sub(x.ret,axis=0).apply(lambda r:(r>0).mean() if r.notna().all() else np.nan,axis=1))
    z=z.assign(y=x.nifty.shift(-h)/x.nifty-1).dropna()
    pivot=int(len(z)*.7)
    if pivot-h < z.shape[1]+3 or len(z)-pivot<4: return {}
    y=z.pop('y').to_numpy()
    a=np.column_stack([np.ones(len(z)),z])
    b=np.linalg.lstsq(a,y,rcond=None)[0]
    train=z.index.searchsorted(x.index[max(0,x.index.get_loc(z.index[pivot])-h)])
    if train<=a.shape[1] or np.linalg.matrix_rank(a[:train])<a.shape[1]: return {}
    pred=a[pivot:]@np.linalg.lstsq(a[:train],y[:train],rcond=None)[0]
    def score(actual,estimate,null):
        den=np.sum((actual-null)**2)
        return float(1-np.sum((actual-estimate)**2)/den) if den>0 else np.nan
    return dict(n=len(z),test=len(pred),fit=score(y,a@b,y.mean()),
                holdout=score(y[pivot:],pred,y[:train].mean()),**dict(zip(['intercept',*z.columns],b)))

def rotation(x):
    r=x[SECTORS].pct_change(fill_method=None).dropna()
    if len(r)<3 or (r.std()==0).any(): raise ValueError('Need varying sector closes on at least four adjacent dates')
    vals,vec=np.linalg.eigh(r.corr().values)
    v=vec[:,-1]
    if v.sum()<0: v=-v
    rel=(1+r).prod()-(1+x.ret.loc[r.index]).prod()
    return r.corr(),pd.DataFrame({'Return':(1+r).prod()-1,'vs Nifty':rel,'PC1 loading':v}).sort_values('vs Nifty',ascending=False),vals[-1]/vals.sum()

def garch(x):
    # Gaussian quasi-likelihood, variance in squared percentage points.
    y=x.ret.dropna().to_numpy()*100
    if len(y)<250 or y.std()==0: return None
    e=(y-y.mean())**2
    def path(q):
        w,a,b=q
        s=np.empty(len(e)+1); s[0]=e.mean()
        for i,u in enumerate(e): s[i+1]=w+a*u+b*s[i]
        return s
    def loss(q):
        s=path(q)[:-1]
        return .5*np.sum(np.log(s)+e/s)
    fit=minimize(loss,[e.mean()*.05,.07,.88],method='SLSQP',
        bounds=[(1e-8,None),(0,.999),(0,.999)],constraints={'type':'ineq','fun':lambda q:.999-q[1]-q[2]})
    return np.sqrt(path(fit.x)[-1])/100 if fit.success else None

def study(x,events):
    rows=[]
    for date,name in events:
        t=pd.Timestamp(date)
        if t not in x.index: continue
        i=x.index.get_loc(t)
        rows.append([name,date,*[x.nifty.iloc[i+k]/x.nifty.iloc[i-1]-1 if i>0 and i+k<len(x) else np.nan for k in (0,1,5)]])
    return pd.DataFrame(rows,columns=['Event','Date','Day 0','Through +1','Through +5'])

def backtest(x,threshold=0,fee=3,stt=1):
    # t signal is known after the close. Trade at close t+1, first return ends at t+2.
    if min(fee,stt)<0: raise ValueError('Costs must be nonnegative')
    valid=x.fii.notna() & x.vix.diff().notna()
    a=valid.shift(2,fill_value=False)
    if not a.any(): raise ValueError('No matched returns')
    y=x.loc[a.idxmax():a[a].index[-1]]
    if not a.loc[y.index].all(): raise ValueError('Missing signal inside backtest. Select a contiguous window.')
    held=((x.fii>threshold)&(x.vix.diff()<0)).shift(2,fill_value=False).loc[y.index].astype(int)
    def run(pos):
        prev=pos.shift(fill_value=0)
        buy=(pos>prev).astype(int); sell=(pos<prev).astype(int)
        entry=1-buy*fee/1e4
        exit_cost=1-sell*(fee+stt)/1e4
        net=entry*exit_cost*(1+y.ret*pos)
        net.iloc[-1]*=1-pos.iloc[-1]*(fee+stt)/1e4
        return net-1
    returns=pd.DataFrame({'Rule':run(held),'Hold':run(held*0+1)})
    nav=(1+returns).cumprod()
    metrics=[]
    for name in returns:
        r=returns[name]; wealth=nav[name]
        metrics.append([name,len(r),wealth.iloc[-1]-1,wealth.iloc[-1]**(252/len(r))-1 if len(r)>=252 else np.nan,
            r.mean()/r.std()*np.sqrt(252) if len(r)>=30 and r.std()>0 else np.nan,
            (wealth/wealth.cummax().clip(lower=1)-1).min(),(r>0).mean()])
    # Newey-West test of mean paired daily difference, Bartlett weights.
    d=(returns.Rule-returns.Hold).to_numpy(); u=d-d.mean(); n=len(u)
    variance=u@u+2*sum((1-j/6)*(u[j:]@u[:-j]) for j in range(1,min(n,6)))
    p=2*norm.sf(abs(d.mean())*n/np.sqrt(variance)) if variance>0 else np.nan
    return nav.assign(Exposure=held),pd.DataFrame(metrics,columns=['Series','Days','Total','CAGR','Sharpe','Max drawdown','Win days']).set_index('Series'),p

def screen(prices,fundamentals,members,asof):
    t=pd.Timestamp(asof)
    m=members[(members.valid_from<=t)&(members.valid_until.isna()|(members.valid_until>t))]
    f=fundamentals[fundamentals.available_on<=t].sort_values('available_on').drop_duplicates('symbol',keep='last').set_index('symbol')
    p=prices.loc[:t]
    if len(p)<64: raise ValueError('Need 64 sessions')
    s=f.reindex(m.symbol.unique()).assign(momentum=p.iloc[-1]/p.iloc[-64]-1)
    s=s[['momentum','roe','debt_equity','pe']].replace([np.inf,-np.inf],np.nan).dropna()
    s=s[(s.pe>0)&(s.debt_equity>=0)]
    rank=s.rank(pct=True)
    s['score']=(rank.momentum+(rank.roe+(-s.debt_equity).rank(pct=True))/2+(-s.pe).rank(pct=True))/3
    return s.nlargest(20,'score')

EVENTS=[('2026-10-07','RBI policy'),('2026-12-04','RBI policy')]
if __name__=='__main__':
    x=clean()
    print(flows(x),regression(x),regression(x,5),regression(x,1,True),rotation(x)[1:],study(x,EVENTS),backtest(x)[1:],sep='\n')
