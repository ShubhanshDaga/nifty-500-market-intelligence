"""Build a portable Power BI project with a self-contained Power Query snapshot."""
import json
from pathlib import Path
from research import clean, backtest, SECTORS, pd

def build(folder="PowerBI"):
    root = Path(folder)
    def save(name, data):
        target = root/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf8')
    save('Nifty.pbip',dict(version='1.0',artifacts=[dict(report=dict(path='Nifty.Report'))],settings=dict(enableAutoRecovery=True)))
    save('Nifty.Report/definition.pbir',dict(version='4.0',datasetReference=dict(byPath=dict(path='../Nifty.SemanticModel'))))
    save('Nifty.SemanticModel/definition.pbism',dict(version='1.0',settings={}))
    x=clean()
    nav,_,_=backtest(x)
    data=x[['nifty','vix','fii','dii']].copy()
    data['Move']=100*x.ret
    data['NextMove']=100*x.ret.shift(-1)
    aligned=x[['nifty',*SECTORS]].dropna()
    rebased=100*aligned/aligned.iloc[0]
    for key in rebased:
        data[key+'Base']=rebased[key]
    for key in nav:
        data[key]=nav[key]*(1 if key=='Exposure' else 100)
    labels=['Nifty close','India VIX','FII net','DII net','Same day','Next session',
            'Nifty 50',*['Nifty '+s for s in SECTORS],'Flow rule','Buy and hold','Invested']
    cols=[dict(name='Session',dataType='string',sourceColumn='Session')]
    measures=[]
    for k,label in zip(data,labels,strict=True):
        cols.append(dict(name=k,dataType='double',sourceColumn=k,isHidden=True))
        measures.append(dict(name=label,expression=f"AVERAGE('Daily'[{k}])",formatString='#,0.00'))
    schema='Session=text, '+', '.join(k+'=nullable number' for k in data)
    rows=['{"'+str(d.date())+'", '+', '.join('null' if pd.isna(v) else str(round(v,6)) for v in row)+'}' for d,row in data.iterrows()]
    query='#table(type table ['+schema+'], {\n'+',\n'.join(rows)+'\n})'
    table=dict(name='Daily',columns=cols,measures=measures,partitions=[dict(name='Daily',mode='import',source=dict(type='m',expression=query.splitlines()))])
    save('Nifty.SemanticModel/model.bim',dict(name='Nifty',compatibilityLevel=1550,model=dict(culture='en-US',tables=[table])))
    prefix='Nifty.Report/definition/'
    url='https://developer.microsoft.com/json-schemas/fabric/item/report/definition/'
    def report(file,kind,ver,**values):
        save(prefix+file,{'$schema':url+kind+'/'+ver+'/schema.json',**values})
    report('version.json','versionMetadata','1.0.0',version='2.0.0')
    report('report.json','report','2.0.0',themeCollection=dict(baseTheme=dict(name='CY24SU10',reportVersionAtImport='5.59',type='SharedResources')))
    pages=[
        ('Market Overview',[('Nifty 50  |  Closing level',[0]),('India VIX  |  Closing level',[1])]),
        ('Flows',[('Net institutional flows  |  INR crore',[2,3]),('Nifty 50 returns by flow date  |  %',[4,5])]),
        ('Sectors',[('Banks and IT  |  18 Nov 2026 = 100',[6,7,8]),('Consumption and healthcare  |  18 Nov 2026 = 100',[6,9,10,11])]),
        ('Backtest',[('Wealth after costs  |  Starting capital INR 100',[12,13]),('Rule exposure  |  1 = invested, 0 = cash',[14])])]
    names=[f'{i+1:020x}' for i in range(len(pages))]
    report('pages/pages.json','pagesMetadata','1.0.0',pageOrder=names,activePageName=names[0])
    def projection(key,kind='Measure'):
        obj=dict(field={kind:dict(Expression=dict(SourceRef=dict(Entity='Daily')),Property=key)},queryRef='Daily.'+key)
        if kind=='Column': obj['active']=True
        return obj
    def lit(v): return dict(expr=dict(Literal=dict(Value=v)))
    for i,(page,charts) in enumerate(pages):
        path='pages/'+names[i]+'/'
        report(path+'page.json','page','1.0.0',name=names[i],displayName=page,displayOption='FitToPage',width=1280,height=720)
        for j,(title,ids) in enumerate(charts):
            name=f'{100+i*2+j:020x}'
            state=dict(Category=dict(projections=[projection('Session','Column')]),Y=dict(projections=[projection(labels[k]) for k in ids]))
            sort=dict(sort=[dict(field=projection('Session','Column')['field'],direction='Ascending')])
            chart='clusteredColumnChart' if i==1 or ids==[14] else 'lineChart'
            visual=dict(visualType=chart,query=dict(queryState=state,sortDefinition=sort),visualContainerObjects=dict(title=[dict(properties=dict(show=lit('true'),text=lit("'"+title+"'")))]))
            report(path+'visuals/'+name+'/visual.json','visualContainer','2.1.0',name=name,position=dict(x=30,y=20+j*350,z=j,width=1220,height=330,tabOrder=j),visual=visual)

if __name__=='__main__':
    build()
