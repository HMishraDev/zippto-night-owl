-- Run from the project root. All source files are read-only.
SET threads = 1;
SET preserve_insertion_order = true;

CREATE TEMP TABLE raw_orders AS
SELECT row_number() OVER () AS raw_row_number, *
FROM read_csv('data/raw/orders.csv', header = true, all_varchar = true);

CREATE TEMP TABLE time_orders AS
WITH parsed AS (
    SELECT * EXCLUDE (created_at),
        source_system = 'legacy_pos' AS is_utc,
        CASE WHEN source_system = 'legacy_pos'
             THEN CAST(replace(created_at, 'Z', '') AS TIMESTAMP) + INTERVAL '5 hours 30 minutes'
             ELSE CAST(created_at AS TIMESTAMP) END AS created_at_ist
    FROM raw_orders
)
SELECT *, CAST(created_at_ist AS DATE) AS order_date_ist,
    CAST(hour(created_at_ist) AS INTEGER) AS order_hour_ist,
    hour(created_at_ist) >= 0 AND hour(created_at_ist) < 4 AS is_night,
    created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
    CAST(date_diff('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) // 7 + 1 AS INTEGER) AS week_num
FROM parsed;

CREATE TEMP TABLE city_orders AS
SELECT * EXCLUDE (city),
    CASE lower(trim(city))
        WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
        ELSE trim(city) END AS city
FROM time_orders;

-- Prefer app, then legacy_pos. Resolve remaining ties by original CSV position.
CREATE TEMP TABLE ranked_orders AS
SELECT *, row_number() OVER (
    PARTITION BY order_id ORDER BY
    CASE source_system WHEN 'app' THEN 0 WHEN 'legacy_pos' THEN 1 ELSE 2 END,
    raw_row_number
) AS canonical_rank
FROM city_orders;
CREATE TEMP TABLE dedup_orders AS
SELECT * EXCLUDE (canonical_rank) FROM ranked_orders WHERE canonical_rank = 1;
CREATE TEMP TABLE non_test_orders AS
SELECT * FROM dedup_orders
WHERE NOT (coalesce(try_cast(is_test AS BOOLEAN), false)
           OR coalesce(customer_id = 'C_TEST_QA', false)
           OR coalesce(order_id LIKE 'T%', false));

CREATE TEMP TABLE refunds_clean AS
SELECT * EXCLUDE (raw_row_number, gmv, discount, delivery_fee, promised_minutes, delivered_minutes, is_test),
    CAST(gmv AS DOUBLE) AS gmv,
    CAST(discount AS DOUBLE) AS discount,
    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    CAST(promised_minutes AS INTEGER) AS promised_minutes,
    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    CAST(is_test AS BOOLEAN) AS is_test,
    replace(order_id, '-R', '') AS parent_order_id,
    abs(CAST(gmv AS DOUBLE)) AS refund_gmv
FROM non_test_orders WHERE status = 'REFUNDED';

CREATE TEMP TABLE delivered_base AS
SELECT * FROM non_test_orders WHERE status = 'DELIVERED';

CREATE TEMP TABLE orders_clean AS
WITH refund_totals AS (
    SELECT parent_order_id, sum(refund_gmv) AS refund_gmv
    FROM refunds_clean GROUP BY parent_order_id
)
SELECT d.* EXCLUDE (raw_row_number, gmv, delivered_minutes, promised_minutes, discount, delivery_fee, is_test),
    CAST(d.gmv AS DOUBLE) AS gmv,
    CAST(d.discount AS DOUBLE) AS discount,
    CAST(d.delivery_fee AS DOUBLE) AS delivery_fee,
    CAST(d.promised_minutes AS INTEGER) AS promised_minutes,
    CAST(d.delivered_minutes AS DOUBLE) AS delivered_minutes,
    CAST(d.is_test AS BOOLEAN) AS is_test,
    coalesce(r.refund_gmv, 0.0) AS refund_gmv,
    r.parent_order_id IS NOT NULL AS is_refunded,
    CAST(d.gmv AS DOUBLE) - coalesce(r.refund_gmv, 0.0) AS net_gmv,
    CAST(d.delivered_minutes AS DOUBLE) <= CAST(d.promised_minutes AS INTEGER) AS is_on_time
FROM delivered_base d LEFT JOIN refund_totals r ON d.order_id = r.parent_order_id;

-- Audit counts describe each stage. Refund separation is a split, not a deletion.
CREATE TEMP TABLE data_quality_audit AS
SELECT 1 AS step, 'timestamp_standardization' AS operation,
    (SELECT count(*) FROM raw_orders) AS before_rows, (SELECT count(*) FROM time_orders) AS after_rows,
    'UTC converted: ' || (SELECT count(*) FROM time_orders WHERE is_utc) AS details
UNION ALL SELECT 2, 'city_standardization', (SELECT count(*) FROM time_orders), (SELECT count(*) FROM city_orders),
    'Raw variants: ' || (SELECT count(DISTINCT city) FROM raw_orders) || '; clean cities: ' || (SELECT count(DISTINCT city) FROM city_orders)
UNION ALL SELECT 3, 'deduplicate_order_id', (SELECT count(*) FROM city_orders), (SELECT count(*) FROM dedup_orders),
    'Removed non-refund: ' || (SELECT count(*) FROM ranked_orders WHERE canonical_rank > 1 AND status <> 'REFUNDED')
    || '; refund: ' || (SELECT count(*) FROM ranked_orders WHERE canonical_rank > 1 AND status = 'REFUNDED')
    || '; full-row duplicates in raw: ' || ((SELECT count(*) FROM raw_orders) -
       (SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE(raw_row_number) FROM raw_orders) q))
UNION ALL SELECT 4, 'remove_test_orders', (SELECT count(*) FROM dedup_orders), (SELECT count(*) FROM non_test_orders),
    'Removed test rows: ' || ((SELECT count(*) FROM dedup_orders) - (SELECT count(*) FROM non_test_orders))
UNION ALL SELECT 5, 'separate_refunds', (SELECT count(*) FROM non_test_orders),
    (SELECT count(*) FROM non_test_orders WHERE status <> 'REFUNDED'),
    'Refund rows saved: ' || (SELECT count(*) FROM refunds_clean)
    || '; matched to delivered: ' || (SELECT count(*) FROM refunds_clean r WHERE EXISTS
        (SELECT 1 FROM delivered_base d WHERE d.order_id = r.parent_order_id))
UNION ALL SELECT 6, 'filter_delivered', (SELECT count(*) FROM non_test_orders WHERE status <> 'REFUNDED'),
    (SELECT count(*) FROM delivered_base),
    'Cancelled excluded: ' || (SELECT count(*) FROM non_test_orders WHERE status = 'CANCELLED')
UNION ALL SELECT 7, 'join_refunds_and_compute_metrics', (SELECT count(*) FROM delivered_base),
    (SELECT count(*) FROM orders_clean), 'Refunds aggregated by parent ID before left join';

COPY (SELECT * FROM refunds_clean ORDER BY order_id) TO 'data/processed/refunds_clean.parquet' (FORMAT PARQUET);
COPY (SELECT * FROM orders_clean ORDER BY order_id) TO 'data/processed/orders_clean.parquet' (FORMAT PARQUET);
COPY (SELECT *, before_rows - after_rows AS removed_rows FROM data_quality_audit ORDER BY step)
TO 'data/processed/data_quality_audit.csv' (HEADER, FORMAT CSV);
