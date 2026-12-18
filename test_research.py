import unittest,io
from research import *
from collect import cash
class Research(unittest.TestCase):
    def test_pilot(self):
        x=clean()
        self.assertEqual((len(x),x.vix.count()),(62,21))
        self.assertAlmostEqual(regression(x)['holdout'],-.10123528,places=6)
        self.assertAlmostEqual(rotation(x)[2],.53751167,places=6)
        self.assertEqual(study(x,EVENTS).shape,(2,5))
        self.assertIsNone(garch(x))
    def test_execution(self):
        x=clean()
        nav,m,p=backtest(x)
        self.assertEqual(len(nav),18)
        self.assertAlmostEqual(m.loc['Rule','Total'],-.010378,places=5)
        self.assertAlmostEqual(p,.78338,places=4)
        expected=((x.fii>0)&(x.vix.diff()<0)).shift(2).loc[nav.index].astype(int)
        self.assertTrue(nav.Exposure.equals(expected))
        self.assertTrue((backtest(x,fee=0,stt=0)[1].Total>=m.Total).all())
        self.assertAlmostEqual(backtest(x,1e9)[1].loc['Rule','Total'],0)
        x.loc[x.index[-5],'vix']=np.nan
        with self.assertRaises(ValueError): backtest(x)
    def test_inputs(self):
        f=cash(io.StringIO('date,category,buy,sell\n01/12/2026,FPI,10,15\n01/12/2026,DII,30,5'))
        self.assertEqual(f.iloc[0].tolist(),[-5,25])
        with self.assertRaises(ValueError):clean(io.StringIO(pd.concat([clean(),clean()]).to_csv()))
    def test_asof(self):
        t=pd.date_range('2023-01-01',periods=300)
        p=pd.DataFrame({'A':np.arange(300)+100,'B':np.arange(300)+200},index=t)
        f=pd.DataFrame({'symbol':['A','B','A'],'available_on':[t[0],t[0],t[-1]],'roe':[1,2,999],'debt_equity':[1]*3,'pe':[12]*3})
        m=pd.DataFrame({'symbol':['A','B'],'valid_from':[t[0]]*2,'valid_until':[pd.NaT,t[50]]})
        s=screen(p,f,m,t[-2])
        self.assertEqual(s.index.tolist(),['A']);self.assertEqual(s.roe.iloc[0],1)
        x=pd.DataFrame({'ret':np.random.default_rng(20).normal(0,.01,len(t))})
        self.assertGreater(garch(x),0)
if __name__=='__main__':unittest.main()
