"""Daily or backfill job. Only use sources you are permitted to access."""
from pathlib import Path
import argparse,io,os
import pandas as pd
import numpy as np
from research import clean, HERE, SECTORS

INDEX={'^NSEI':'nifty','^INDIAVIX':'vix','^NSEBANK':'Bank','^CNXIT':'IT',
       '^CNXFMCG':'FMCG','^CNXAUTO':'Auto','^CNXPHARMA':'Pharma'}
MACRO={'INR=X':'usd_inr','CL=F':'crude'}
URL='https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv'

def cash(file):
    raw=pd.read_csv(file)
    if {'date','fii','dii'}<=set(raw):
        return raw.assign(date=pd.to_datetime(raw.date)).set_index('date')[['fii','dii']]
    raw.columns=raw.columns.str.strip().str.lower()
    raw['date']=pd.to_datetime(raw.date,dayfirst=True)
    raw['type']=raw.category.str.upper().str.strip().replace({'FII/FPI':'fii','FPI':'fii','FII':'fii','DII':'dii'})
    if 'net' not in raw:
        raw['net']=pd.to_numeric(raw.buy.astype(str).str.replace(',',''))-pd.to_numeric(raw.sell.astype(str).str.replace(',',''))
    raw['net']=pd.to_numeric(raw.net.astype(str).str.replace(',',''))
    return raw.pivot(index='date',columns='type',values='net')[['fii','dii']]

def members(file):
    if file: return pd.read_csv(file)
    import requests
    response=requests.get(URL,timeout=30)
    response.raise_for_status()
    z=pd.read_csv(io.BytesIO(response.content))
    return pd.DataFrame({'symbol':z.Symbol+'.NS','sector':z.Industry})

def fetch(symbols,start,end):
    import yfinance as yf
    frames=[]; missing=[]
    for j in range(0,len(symbols),20):
        batch=symbols[j:j+20]
        data=yf.download(batch,start=start,end=end,group_by='ticker',auto_adjust=True,
                         progress=False,threads=3,timeout=20,multi_level_index=True)
        for sym in batch:
            if sym not in data.columns.get_level_values(0):
                missing.append(sym); continue
            y=data[sym][['Open','High','Low','Close','Volume']].dropna(subset=['Close']).copy()
            if y.empty: missing.append(sym); continue
            y.columns=['open','high','low','close','volume']
            y.index=pd.to_datetime(y.index).tz_localize(None).normalize()
            y.index.name='date'; y['symbol']=sym
            y['review']=(y.close.pct_change(fill_method=None).abs()>.2)|(y.high<y.low)|(y.volume<0)
            frames.append(y.reset_index())
    if not frames: raise ValueError('No prices. Check availability and ticker permissions.')
    prices=pd.concat(frames,ignore_index=True)
    if prices.duplicated(['symbol','date']).any(): raise ValueError('Duplicate bars')
    return prices,missing

def load(prices,sectors,flows,membership=None,fundamentals=None):
    import psycopg
    with psycopg.connect(os.environ['DATABASE_URL']) as conn,conn.cursor() as c:
        c.executemany('INSERT INTO dim_date VALUES (%s) ON CONFLICT DO NOTHING',[(d.date(),) for d in sorted(set(prices.date)|set(flows.index))])
        c.executemany('INSERT INTO dim_sector VALUES (%s) ON CONFLICT DO NOTHING',[(s,) for s in set(sectors.values())])
        c.executemany('INSERT INTO dim_stock VALUES (%s,%s,%s) ON CONFLICT(symbol) DO UPDATE SET sector=excluded.sector',
            [(s,sectors.get(s),'index' if s in INDEX else 'macro' if s in MACRO else 'stock') for s in set(prices.symbol)|set(sectors)])
        def tuples(df):
            return df.astype(object).where(df.notna(),None).itertuples(index=False,name=None)
        c.executemany('''INSERT INTO fact_prices VALUES (%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT(symbol,session) DO UPDATE SET open_price=excluded.open_price,high_price=excluded.high_price,
            low_price=excluded.low_price,close_price=excluded.close_price,volume=excluded.volume''',
            tuples(prices[['date','symbol','open','high','low','close','volume']]))
        c.executemany('INSERT INTO fact_flows VALUES (%s,%s,%s) ON CONFLICT(session) DO UPDATE SET fii_cr=excluded.fii_cr,dii_cr=excluded.dii_cr',tuples(flows.reset_index()))
        if membership:
            m=pd.read_csv(membership)
            c.executemany('INSERT INTO membership VALUES (%s,%s,%s) ON CONFLICT(symbol,valid_from) DO UPDATE SET valid_until=excluded.valid_until',tuples(m[['symbol','valid_from','valid_until']]))
        if fundamentals:
            f=pd.read_csv(fundamentals)
            c.executemany('INSERT INTO fundamentals VALUES (%s,%s,%s,%s,%s) ON CONFLICT(symbol,available_on) DO UPDATE SET pe=excluded.pe,roe=excluded.roe,debt_equity=excluded.debt_equity',tuples(f[['symbol','available_on','pe','roe','debt_equity']]))

def main():
    p=argparse.ArgumentParser()
    for k in ['universe','membership','fundamentals','macro','start','end','flows']: p.add_argument('--'+k)
    p.add_argument('--load',action='store_true'); p.add_argument('--stocks',action='store_true')
    p.add_argument('--out',default='run')
    a=p.parse_args(); out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    end=pd.Timestamp(a.end) if a.end else pd.Timestamp.now(tz='Asia/Kolkata').tz_localize(None).normalize()
    start=pd.Timestamp(a.start) if a.start else end-pd.DateOffset(years=10)
    sectors=members(a.universe).set_index('symbol').sector.to_dict() if a.stocks else {}
    bars,missing=fetch([*INDEX,*MACRO,*sectors],str(start.date()),str(end.date()))
    bars.to_csv(out/'bars.csv',index=False)
    (out/'missing.txt').write_text('\n'.join(missing))
    series=bars.pivot(index='date',columns='symbol',values='close').rename(columns={**INDEX,**MACRO})
    if 'nifty' not in series: raise ValueError('Missing benchmark. See missing.txt')
    flows=cash(a.flows) if a.flows else pd.DataFrame(index=pd.DatetimeIndex([],name='date'),columns=['fii','dii'])
    if flows.index.has_duplicates: raise ValueError('Duplicate flow dates')
    x=series.dropna(subset=['nifty']).reindex(columns=[*INDEX.values(),*MACRO.values()]).join(flows)
    if a.macro:
        macro=pd.read_csv(a.macro,parse_dates=['available_on']).set_index('available_on').sort_index()
        x=pd.merge_asof(x.sort_index(),macro,left_index=True,right_index=True,direction='backward')
    x.to_csv(out/'daily.csv',index_label='date')
    clean(out/'daily.csv')
    bars.loc[bars.symbol.isin(sectors),['date','symbol','close']].to_csv(out/'stocks.csv',index=False)
    print('Nonmissing observations',x.count().to_dict(),'Failed symbols',missing)
    if a.load: load(bars,sectors,flows,a.membership,a.fundamentals)

if __name__=='__main__': main()
