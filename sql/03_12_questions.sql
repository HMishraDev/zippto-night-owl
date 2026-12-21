-- Answers use question, segment, metric, value. Query references are the Q labels below.
CREATE TEMP VIEW launched AS SELECT * FROM orders WHERE since_launch;
CREATE TEMP VIEW assignment AS SELECT * FROM read_csv_auto('data/raw/experiment_assignment.csv');
CREATE TEMP TABLE answers AS
-- Q1
SELECT 1 AS question, 'All' AS segment, 'delivered_orders' AS metric, count(*)::DOUBLE AS value
FROM orders
UNION ALL
-- Q2
SELECT 2, city, 'net_gmv', sum(net_gmv) FROM launched GROUP BY city
UNION ALL
SELECT 2, city, 'rank', rank() OVER (ORDER BY sum(net_gmv) DESC)::DOUBLE FROM launched GROUP BY city
UNION ALL
-- Q3
SELECT 3, 'All', 'night_share_pct', 100.0 * count(*) FILTER (WHERE is_night) / count(*) FROM launched
UNION ALL
-- Q4
SELECT 4, CASE WHEN is_night THEN 'Night' ELSE 'Day' END, 'average_gmv', avg(gmv)
FROM launched GROUP BY is_night
UNION ALL
-- Q5
SELECT 5, CASE WHEN is_night THEN 'Night' ELSE 'Day' END, 'on_time_pct',
    100.0 * avg(CAST(is_on_time AS INTEGER)) FROM launched GROUP BY is_night
UNION ALL
-- Q6
SELECT 6, period, 'margin_per_order', margin_per_order FROM economics_summary
UNION ALL
-- Q7
SELECT 7, city, 'night_margin_per_order', margin_per_order FROM economics_city_period
WHERE period = 'Night' ORDER BY question
;

-- Retain only the lowest city for Q7.
DELETE FROM answers WHERE question = 7 AND value > (SELECT min(value) FROM answers WHERE question = 7);

INSERT INTO answers
-- Q8
SELECT 8, 'All', 'night_repeat_pct', 100.0 * count(*) FILTER (WHERE n >= 2) / count(*)
FROM (SELECT customer_id, count(*) AS n FROM launched WHERE is_night GROUP BY customer_id) x
UNION ALL
-- Q9
SELECT 9, CASE WHEN is_night THEN 'Night' ELSE 'Day' END, 'refund_rate_pct',
    100.0 * sum(refund_gmv) / sum(gmv) FROM launched GROUP BY is_night
UNION ALL
-- Q10
SELECT 10, 'All', 'duplicate_rows_removed', removed_rows::DOUBLE
FROM read_csv_auto('data/processed/data_quality_audit.csv') WHERE operation = 'deduplicate_order_id'
UNION ALL
-- Q11
SELECT 11, 'All', 'utc_raw_rows', count(*)::DOUBLE
FROM read_csv_auto('data/raw/orders.csv', all_varchar = true) WHERE source_system = 'legacy_pos'
;

-- Q12: Keep assigned users with zero orders in the denominator.
CREATE TEMP TABLE experiment_rates AS
WITH night_orders AS (
    SELECT customer_id, count(*) AS n FROM launched WHERE is_night GROUP BY customer_id
)
SELECT a.experiment_group, sum(coalesce(n.n, 0))::DOUBLE / count(*) AS rate
FROM assignment a LEFT JOIN night_orders n USING (customer_id)
GROUP BY a.experiment_group;
INSERT INTO answers
SELECT 12, experiment_group, 'night_orders_per_assigned_user', rate FROM experiment_rates
UNION ALL
SELECT 12, 'free_delivery_vs_control', 'lift_pct', 100.0 * (f.rate / c.rate - 1)
FROM experiment_rates f CROSS JOIN experiment_rates c
WHERE f.experiment_group = 'free_delivery' AND c.experiment_group = 'control';
