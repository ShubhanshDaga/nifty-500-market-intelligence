-- PostgreSQL 15+. Run once in an empty database, then use collect.py --load.
CREATE TABLE dim_date (session date PRIMARY KEY);
CREATE TABLE dim_sector (sector text PRIMARY KEY);
CREATE TABLE dim_stock (symbol text PRIMARY KEY, sector text REFERENCES dim_sector,
 kind text NOT NULL CHECK(kind IN ('stock','index','macro')));
CREATE TABLE fact_prices (
 session date REFERENCES dim_date, symbol text REFERENCES dim_stock,
 open_price double precision, high_price double precision, low_price double precision,
 close_price double precision NOT NULL CHECK(close_price>0), volume bigint CHECK(volume>=0),
 PRIMARY KEY(symbol,session));
CREATE TABLE fact_flows (session date PRIMARY KEY REFERENCES dim_date,
 fii_cr numeric, dii_cr numeric);
CREATE TABLE membership (symbol text REFERENCES dim_stock, valid_from date,
 valid_until date, PRIMARY KEY(symbol,valid_from), CHECK(valid_until>valid_from));
CREATE TABLE fundamentals (symbol text REFERENCES dim_stock, available_on date,
 pe numeric, roe numeric, debt_equity numeric, PRIMARY KEY(symbol,available_on));
CREATE VIEW daily_risk AS
WITH p AS (
 SELECT session,symbol,close_price,
 close_price/LAG(close_price) OVER w-1 AS ret,
 AVG(close_price) OVER (PARTITION BY symbol ORDER BY session ROWS 19 PRECEDING) AS ma20
 FROM fact_prices WINDOW w AS (PARTITION BY symbol ORDER BY session)
)
SELECT *, CASE WHEN COUNT(ret) OVER w=20 THEN STDDEV_SAMP(ret) OVER w*SQRT(252) END AS vol20
FROM p WINDOW w AS (PARTITION BY symbol ORDER BY session ROWS 19 PRECEDING);

-- Membership intervals are half open. Do not backfill today's members.
CREATE VIEW sector_rotation AS
WITH eligible AS (
 SELECT r.session,s.sector,r.symbol,r.ret FROM daily_risk r JOIN dim_stock s USING(symbol)
 WHERE s.kind='stock' AND r.ret IS NOT NULL AND EXISTS
 (SELECT 1 FROM membership m WHERE m.symbol=r.symbol AND m.valid_from<=r.session
 AND (m.valid_until IS NULL OR r.session<m.valid_until))
), sectors AS (
 SELECT session,sector,AVG(ret) AS equal_weight_return, COUNT(*) AS coverage
 FROM eligible GROUP BY session,sector
)
SELECT *,RANK() OVER (PARTITION BY session ORDER BY equal_weight_return DESC) AS strength
FROM sectors;

CREATE VIEW daily_extremes AS
WITH ranks AS (
 SELECT session,symbol,ret,RANK() OVER (PARTITION BY session ORDER BY ret DESC) AS leader,
 RANK() OVER (PARTITION BY session ORDER BY ret ASC) AS laggard
 FROM daily_risk JOIN dim_stock USING(symbol) WHERE kind='stock' AND ret IS NOT NULL
)
SELECT * FROM ranks WHERE leader<=5 OR laggard<=5;
CREATE VIEW flow_leads AS
WITH n AS (
 SELECT session,ret,LEAD(ret) OVER w AS next_return,
 LEAD(close_price,5) OVER w/close_price-1 AS five_day
 FROM daily_risk WHERE symbol='^NSEI' WINDOW w AS (ORDER BY session)
)
SELECT * FROM n LEFT JOIN fact_flows USING(session);
