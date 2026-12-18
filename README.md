# Nifty 500 Market Intelligence

**Do institutional flows, India VIX and sector rotation help forecast Nifty 50 returns?**

[Open the interactive dashboard](https://shubhanshdaga.github.io/nifty-500-market-intelligence/) · [Get the report, Excel and Power BI files](https://shubhanshdaga.github.io/nifty-500-market-intelligence/downloads.html) · [Explore the notebook](analysis.ipynb)

Foreign institutional flows moved with the market on the trading day. By the next session the correlation had fallen from **0.441 to 0.139**. On 19 unseen observations, a model using both foreign and domestic flows produced **10.1% more squared error** than a forecast based on the training mean.

The Nifty 500 is the target universe for the stock screener. The published pilot covers **62 Nifty 50 closes** from 18 September to 17 December 2026, with 21 matched India VIX and sector observations starting on 18 November. The ten-year constituent backfill requires additional data.

## Explore the results

| Dashboard page | Question | Pilot result |
| --- | --- | --- |
| Market overview | How did returns vary by India VIX? | Mean next return was −0.13% below 15 (8 pairs) and +0.23% from 15 to below 20 (12 pairs). No high-VIX observations. |
| Flows | Did foreign selling precede declines? | Nifty 50 gained 0.062% on average in the session after net selling. Next-day Pearson p = 0.286 for FII and 0.239 for DII. |
| Sectors | Which sector led over 20 matched returns? | Pharma gained 10.88% versus 1.71% for the benchmark. The first principal component explained 53.8% of standardised sector variance. |
| Backtest | Did buying after foreign inflows and a VIX decline help? | The rule lost 1.04% versus a 0.61% loss for buy and hold after assumed costs. Maximum drawdowns were 2.02% and 1.92% respectively. |

In the **Backtest** view, raise the FII threshold and watch exposure and wealth change. The public dashboard uses a fixed snapshot. The Streamlit app also accepts replacement files, runs statistical tests and exports the equity curves.

## Reproduce the pilot

Use Python 3.11 or 3.12 from the repository root.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python research.py
python powerbi.py
streamlit run app.py
```

- [research.py](research.py) implements the analysis. [test_research.py](test_research.py) exercises time alignment, costs, data gaps and model safeguards.
- [analysis.ipynb](analysis.ipynb) runs in Jupyter with the same dependencies. An optional dictionary-based sentiment experiment uses user-supplied headlines and first available sessions.
- [powerbi.py](powerbi.py) generates four editable pages and a semantic model. Open PowerBI/Nifty.pbip and refresh the imported snapshot. Keep the report and model folders together. The JSON structure was checked, but Power BI Desktop rendering is unverified.
- The [research pack](https://shubhanshdaga.github.io/nifty-500-market-intelligence/downloads.html) includes a two-page findings report, the Power BI project and an Excel workbook with a monthly flow PivotTable and a daily sector return matrix. September and December are partial months.

## Method

1. Align observations to benchmark dates. Leave missing values blank. Compare net foreign (FII) and domestic (DII) institutional activity in INR crore with same-day, next-session and five-session returns. Five-session windows overlap.
2. Fit ordinary least squares using flows in units of INR 1,000 crore. Split chronologically at 70% and exclude training rows whose targets reach the test window. Next-day full-sample R² was 0.023. Holdout R² against the training mean was −0.101. The five-session holdout score was −1.488. Adding the change in VIX and the fraction of sectors beating Nifty gave −0.137 on only six test rows. These samples differ, so the scores cannot establish incremental predictive value.
3. Form the signal after close t when FII net buying exceeds zero and VIX falls. Enter or exit at close t+1. The first affected return ends at close t+2. Charge both portfolios 3 basis points per side plus an illustrative 1 basis point of sale STT, including final liquidation. Actual taxes depend on instrument and date. The price index excludes dividends and cash earns zero.
4. Compare paired daily differences using a Newey–West variance estimate with five lags. The exploratory p-value was 0.783 across just 18 intervals. The rule was invested for seven. Positive days were 11.1% versus 50% including flat days in the denominator. Suppress Sharpe below 30 returns, CAGR below 252 and GARCH(1,1) below 250.
5. Measure cumulative changes from the prior close around two RBI announcements. Upload a dated calendar for Budget, election or earnings windows. These raw event returns do not establish causation.

## Extend to constituent data

[collect.py](collect.py) requests adjusted OHLCV, sector indices, India VIX, USD/INR and crude via yfinance. Its default lookback is ten years. Supply an authorised local or remote flow CSV. Inspect missing.txt, coverage and corporate actions before using results. The external backfill and PostgreSQL load require a connected environment and have not been validated end to end.

```sh
python collect.py --flows flows.csv --out run
python collect.py --stocks --universe universe.csv --flows flows.csv --macro macro.csv --out run
```

Upload run/daily.csv in Streamlit. To persist the data, set DATABASE_URL locally, initialise an empty PostgreSQL database with [warehouse.sql](warehouse.sql), then repeat the collection command with --load. SQL views use window functions for rolling risk, relative ranks and sector returns.

| Input | CSV columns |
| --- | --- |
| Net flows | date,fii,dii |
| Equity universe | symbol,sector with Yahoo symbols such as RELIANCE.NS |
| Macro releases | available_on,repo,cpi |
| Adjusted prices | date,symbol,close |
| Fundamentals | symbol,available_on,pe,roe,debt_equity |
| Membership | symbol,valid_from,valid_until with an exclusive end or blank |
| Events | date,event |

The screener ranks up to 20 eligible names by equal weights on 63-session momentum, quality (high ROE and low leverage) and value (low positive PE). Use financial publication dates and historical membership intervals. The default [current list](https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv) alone introduces survivorship bias. Include former constituents in historical universes. No historical stock rankings are claimed for the pilot.

## Sources

- [Nexus / Sidewise](https://nexus.sidewise.in/fii_dii.php) for Nifty 50 levels and rounded net flows. [NSE institutional activity](https://data.nseindia.com/institutional-investors) explains provisional data. The 18 December observation was excluded because closing values differed across sources.
- Investing.com historical series for [India VIX](https://www.investing.com/indices/india-vix-historical-data), [Bank](https://www.investing.com/indices/bank-nifty-historical-data), [IT](https://www.investing.com/indices/cnx-it-historical-data), [FMCG](https://www.investing.com/indices/cnx-fmcg-historical-data), [Auto](https://www.investing.com/indices/cnx-auto-historical-data) and [Pharma](https://www.investing.com/indices/cnx-pharma-historical-data).
- [RBI monetary policy archive](https://rbi.org.in/Scripts/Annualpolicy.aspx) for the policy calendar.

Historical research only. Short windows, revised flows, price proxies and parameter selection limit generalisation. Past performance does not predict future results.
