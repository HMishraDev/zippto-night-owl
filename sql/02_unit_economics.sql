-- Read-only inputs. Allocate each occupied store-night across its night orders.
-- Allocate empty store-nights equally across 00, 01, 02, 03 for hourly reporting.
CREATE TEMP VIEW orders AS SELECT * FROM read_parquet('data/processed/orders_clean.parquet');
CREATE TEMP VIEW stores AS SELECT * FROM read_csv_auto('data/raw/stores.csv');
CREATE TEMP VIEW costs AS SELECT * FROM read_json_auto('data/raw/cost_sheet.json');
CREATE TEMP VIEW rider_costs AS SELECT * FROM read_csv_auto('data/raw/cost_rider_by_hour.csv');

CREATE TEMP TABLE calendar AS
SELECT CAST(day AS DATE) AS order_date_ist
FROM generate_series(DATE '2026-09-28', (SELECT max(order_date_ist) FROM orders), INTERVAL 1 DAY) t(day);
CREATE TEMP TABLE night_grid AS
SELECT s.store_id, s.city, c.order_date_ist
FROM stores s CROSS JOIN calendar c WHERE s.night_enabled;
CREATE TEMP TABLE night_counts AS
SELECT store_id, order_date_ist, count(*) AS n
FROM orders WHERE since_launch AND is_night GROUP BY ALL;
CREATE TEMP TABLE store_nights AS
SELECT g.*, coalesce(n.n, 0) AS n FROM night_grid g
LEFT JOIN night_counts n USING (store_id, order_date_ist);

-- Cost is charged to orders only for enabled store-nights.
CREATE TEMP TABLE order_economics AS
SELECT o.*,
    CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS period,
    CASE WHEN order_hour_ist < 4 THEN lpad(CAST(order_hour_ist AS VARCHAR), 2, '0')
         WHEN order_hour_ist < 6 THEN '04-05' WHEN order_hour_ist < 22 THEN '06-21'
         ELSE '22-23' END AS hour_band,
    o.gmv * c.gross_margin_on_goods - o.discount * c.gross_margin_on_goods + o.delivery_fee AS net_revenue,
    (o.net_gmv - o.discount) * c.gross_margin_on_goods + o.delivery_fee AS revenue_after_refunds,
    r.rider_cost_per_order AS rider_cost, c.packaging_cost_per_order AS packaging_cost,
    CASE WHEN o.is_night AND g.n > 0 THEN c.night_store_cost_per_store_per_night_inr / g.n
         ELSE 0 END AS store_cost
FROM orders o CROSS JOIN costs c
LEFT JOIN rider_costs r ON o.order_hour_ist = r.hour
LEFT JOIN store_nights g ON o.store_id = g.store_id AND o.order_date_ist = g.order_date_ist
WHERE o.since_launch;

CREATE TEMP TABLE empty_cost_hours AS
SELECT g.city, lpad(CAST(h.hour AS VARCHAR), 2, '0') AS hour_band, 'Night' AS period,
    c.night_store_cost_per_store_per_night_inr / 4 AS store_cost
FROM store_nights g CROSS JOIN range(0, 4) h(hour) CROSS JOIN costs c WHERE g.n = 0;

-- Add zero-order cost records with zero order counts and zero variable amounts.
CREATE TEMP TABLE econ_components AS
SELECT city, period, hour_band, 1 AS order_count, gmv, discount, refund_gmv AS refunds,
    delivery_fee, net_revenue, revenue_after_refunds, rider_cost, packaging_cost, store_cost
FROM order_economics
UNION ALL
SELECT city, period, hour_band, 0, 0, 0, 0, 0, 0, 0, 0, 0, store_cost FROM empty_cost_hours;

CREATE TEMP TABLE economics_city_hour AS
WITH totals AS (
    SELECT city, hour_band, period, sum(order_count) AS orders, sum(gmv) AS gmv,
        sum(discount) AS discount, sum(refunds) AS refunds, sum(delivery_fee) AS delivery_fee,
        sum(net_revenue) AS net_revenue, sum(revenue_after_refunds) AS revenue_after_refunds,
        sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost, sum(store_cost) AS night_store_cost
    FROM econ_components GROUP BY ALL
)
SELECT *, net_revenue - rider_cost - packaging_cost - night_store_cost AS contribution_margin,
    (net_revenue - rider_cost - packaging_cost - night_store_cost) / nullif(orders, 0) AS margin_per_order
FROM totals;

CREATE TEMP TABLE economics_city_period AS
WITH totals AS (
    SELECT city, period, sum(orders) AS orders, sum(gmv) AS gmv, sum(discount) AS discount,
        sum(refunds) AS refunds, sum(delivery_fee) AS delivery_fee, sum(net_revenue) AS net_revenue,
        sum(revenue_after_refunds) AS revenue_after_refunds, sum(rider_cost) AS rider_cost,
        sum(packaging_cost) AS packaging_cost, sum(night_store_cost) AS night_store_cost
    FROM economics_city_hour GROUP BY ALL
)
SELECT *, net_revenue - rider_cost - packaging_cost - night_store_cost AS contribution_margin,
    (net_revenue - rider_cost - packaging_cost - night_store_cost) / nullif(orders, 0) AS margin_per_order
FROM totals;

CREATE TEMP TABLE economics_summary AS
WITH totals AS (
    SELECT period, sum(orders) AS orders, sum(gmv) AS gmv, sum(discount) AS discount,
        sum(refunds) AS refunds, sum(delivery_fee) AS delivery_fee, sum(net_revenue) AS net_revenue,
        sum(revenue_after_refunds) AS revenue_after_refunds, sum(rider_cost) AS rider_cost,
        sum(packaging_cost) AS packaging_cost, sum(night_store_cost) AS night_store_cost
    FROM economics_city_period GROUP BY ALL
)
SELECT *, net_revenue - rider_cost - packaging_cost - night_store_cost AS contribution_margin,
    (net_revenue - rider_cost - packaging_cost - night_store_cost) / nullif(orders, 0) AS margin_per_order
FROM totals;
