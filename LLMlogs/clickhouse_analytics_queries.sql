-- ============================================================================
-- CLICKHOUSE ANALYTICS QUERIES FOR SENTINELLM
-- ============================================================================
-- Collection of useful queries for analyzing historical log data
-- ============================================================================

-- =============================================================================
-- 1. TREND ANALYSIS
-- =============================================================================

-- Daily error trend over last 30 days
SELECT 
    toDate(timestamp) AS day,
    classification,
    count() AS total_logs,
    avg(confidence) AS avg_confidence,
    countIf(is_anomaly = 1) AS anomaly_count
FROM sentinellm.classified_logs
WHERE timestamp >= now() - INTERVAL 30 DAY
GROUP BY day, classification
ORDER BY day DESC, total_logs DESC;

-- Hourly spike detection (anomaly in volume)
WITH hourly_counts AS (
    SELECT 
        toStartOfHour(timestamp) AS hour,
        count() AS log_count
    FROM sentinellm.raw_logs
    WHERE timestamp >= now() - INTERVAL 7 DAY
    GROUP BY hour
),
stats AS (
    SELECT 
        avg(log_count) AS mean,
        stddevPop(log_count) AS stddev
    FROM hourly_counts
)
SELECT 
    h.hour,
    h.log_count,
    s.mean,
    s.stddev,
    (h.log_count - s.mean) / s.stddev AS z_score,
    multiIf(
        (h.log_count - s.mean) / s.stddev > 3, 'Major Spike',
        (h.log_count - s.mean) / s.stddev > 2, 'Spike',
        (h.log_count - s.mean) / s.stddev < -2, 'Drop',
        'Normal'
    ) AS status
FROM hourly_counts h
CROSS JOIN stats s
WHERE (h.log_count - s.mean) / s.stddev > 2 
   OR (h.log_count - s.mean) / s.stddev < -2
ORDER BY h.hour DESC;

-- =============================================================================
-- 2. ERROR PATTERN ANALYSIS
-- =============================================================================

-- Top 10 most frequent error messages
SELECT 
    message,
    count() AS occurrence_count,
    avg(confidence) AS avg_confidence,
    groupArray(5)(source) AS affected_sources,
    max(timestamp) AS last_seen
FROM sentinellm.classified_logs
WHERE classification IN ('error', 'critical')
  AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY message
ORDER BY occurrence_count DESC
LIMIT 10;

-- Error patterns by source
SELECT 
    source,
    classification,
    count() AS total,
    topK(5)(message) AS top_messages,
    avg(confidence) AS avg_confidence
FROM sentinellm.classified_logs
WHERE classification IN ('error', 'critical', 'warning')
  AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY source, classification
ORDER BY total DESC;

-- Cascading failures (errors grouped by time windows)
SELECT 
    toStartOf5Minute(timestamp) AS time_window,
    count() AS error_count,
    uniq(source) AS affected_sources,
    groupArray(10)(DISTINCT classification) AS error_types
FROM sentinellm.classified_logs
WHERE classification IN ('error', 'critical')
  AND timestamp >= now() - INTERVAL 24 HOUR
GROUP BY time_window
HAVING error_count > 10
ORDER BY error_count DESC;

-- =============================================================================
-- 3. ANOMALY ANALYSIS
-- =============================================================================

-- Recent anomalies with context
SELECT 
    timestamp,
    message,
    anomaly_type,
    anomaly_score,
    severity,
    source,
    context
FROM sentinellm.anomalies
WHERE timestamp >= now() - INTERVAL 24 HOUR
ORDER BY anomaly_score DESC
LIMIT 20;

-- Anomaly frequency by type
SELECT 
    anomaly_type,
    count() AS total_occurrences,
    avg(anomaly_score) AS avg_score,
    topK(3)(severity) AS common_severities,
    max(timestamp) AS last_occurrence
FROM sentinellm.anomalies
WHERE timestamp >= now() - INTERVAL 7 DAY
GROUP BY anomaly_type
ORDER BY total_occurrences DESC;

-- Sources with highest anomaly rates
SELECT 
    source,
    count() AS total_logs,
    countIf(is_anomaly = 1) AS anomaly_count,
    (anomaly_count * 100.0 / total_logs) AS anomaly_percentage
FROM sentinellm.classified_logs
WHERE timestamp >= now() - INTERVAL 7 DAY
GROUP BY source
HAVING total_logs > 100
ORDER BY anomaly_percentage DESC
LIMIT 15;

-- =============================================================================
-- 4. MODEL PERFORMANCE TRACKING
-- =============================================================================

-- Classification distribution by model version
SELECT 
    model_version,
    classification,
    count() AS total,
    avg(confidence) AS avg_confidence,
    min(timestamp) AS first_seen,
    max(timestamp) AS last_seen
FROM sentinellm.classified_logs
WHERE timestamp >= now() - INTERVAL 7 DAY
GROUP BY model_version, classification
ORDER BY model_version DESC, total DESC;

-- Low confidence predictions (may need review)
SELECT 
    message,
    classification,
    confidence,
    model_version,
    source,
    timestamp
FROM sentinellm.classified_logs
WHERE confidence < 0.5
  AND timestamp >= now() - INTERVAL 24 HOUR
ORDER BY confidence ASC
LIMIT 50;

-- Model accuracy over time (if labeled data available)
SELECT 
    toDate(timestamp) AS day,
    model_version,
    countIf(is_correct = 1) AS correct_predictions,
    count() AS total_predictions,
    (correct_predictions * 100.0 / total_predictions) AS accuracy
FROM sentinellm.model_training_data
WHERE timestamp >= now() - INTERVAL 30 DAY
GROUP BY day, model_version
ORDER BY day DESC;

-- =============================================================================
-- 5. SERVICE HEALTH MONITORING
-- =============================================================================

-- Service health dashboard
SELECT 
    service,
    count() AS total_logs,
    countIf(classification = 'error') AS errors,
    countIf(classification = 'critical') AS critical,
    countIf(classification = 'warning') AS warnings,
    countIf(is_anomaly = 1) AS anomalies,
    (errors + critical) * 100.0 / total_logs AS error_rate
FROM sentinellm.raw_logs
WHERE timestamp >= now() - INTERVAL 1 HOUR
GROUP BY service
ORDER BY error_rate DESC;

-- Service uptime (based on log activity)
WITH service_activity AS (
    SELECT 
        service,
        toStartOfHour(timestamp) AS hour,
        count() AS log_count
    FROM sentinellm.raw_logs
    WHERE timestamp >= now() - INTERVAL 24 HOUR
    GROUP BY service, hour
)
SELECT 
    service,
    count(DISTINCT hour) AS active_hours,
    24 - active_hours AS missing_hours,
    (active_hours * 100.0 / 24) AS uptime_percentage
FROM service_activity
GROUP BY service
ORDER BY uptime_percentage ASC;

-- =============================================================================
-- 6. SIMILARITY SEARCH (For RAG Context)
-- =============================================================================

-- Find similar logs (example with ngram distance)
-- Replace {target_message} with the actual log message
SELECT 
    message,
    classification,
    confidence,
    timestamp,
    ngramDistance(message, 'ERROR: Database connection timeout') AS similarity
FROM sentinellm.classified_logs
WHERE timestamp >= now() - INTERVAL 7 DAY
  AND confidence >= 0.8
ORDER BY similarity ASC
LIMIT 10;

-- Common error phrases (for building error dictionaries)
SELECT 
    arrayJoin(splitByWhitespace(message)) AS word,
    count() AS frequency
FROM sentinellm.classified_logs
WHERE classification IN ('error', 'critical')
  AND timestamp >= now() - INTERVAL 7 DAY
  AND length(word) > 5
GROUP BY word
ORDER BY frequency DESC
LIMIT 100;

-- =============================================================================
-- 7. CORRELATION ANALYSIS
-- =============================================================================

-- Logs that frequently occur together
WITH log_pairs AS (
    SELECT 
        a.classification AS class_a,
        b.classification AS class_b,
        toStartOfMinute(a.timestamp) AS time_window,
        count() AS co_occurrence
    FROM sentinellm.classified_logs a
    JOIN sentinellm.classified_logs b 
        ON toStartOfMinute(a.timestamp) = toStartOfMinute(b.timestamp)
        AND a.source = b.source
        AND a.classification != b.classification
    WHERE a.timestamp >= now() - INTERVAL 24 HOUR
    GROUP BY class_a, class_b, time_window
)
SELECT 
    class_a,
    class_b,
    count() AS correlation_count,
    avg(co_occurrence) AS avg_co_occurrence
FROM log_pairs
GROUP BY class_a, class_b
ORDER BY correlation_count DESC
LIMIT 20;

-- Time to resolution (error to normal log pattern)
WITH error_times AS (
    SELECT 
        source,
        timestamp AS error_time,
        message
    FROM sentinellm.classified_logs
    WHERE classification = 'error'
      AND timestamp >= now() - INTERVAL 24 HOUR
),
resolution_times AS (
    SELECT 
        source,
        timestamp AS resolution_time
    FROM sentinellm.classified_logs
    WHERE classification IN ('info', 'warning')
      AND timestamp >= now() - INTERVAL 24 HOUR
)
SELECT 
    e.source,
    e.error_time,
    min(r.resolution_time) AS resolution_time,
    dateDiff('second', e.error_time, min(r.resolution_time)) AS resolution_seconds
FROM error_times e
LEFT JOIN resolution_times r 
    ON e.source = r.source 
    AND r.resolution_time > e.error_time
GROUP BY e.source, e.error_time
HAVING resolution_seconds > 0 AND resolution_seconds < 3600
ORDER BY resolution_seconds DESC
LIMIT 20;

-- =============================================================================
-- 8. TRAINING DATA PREPARATION
-- =============================================================================

-- Balanced dataset for model training
SELECT 
    message,
    classification AS label,
    confidence,
    source,
    severity
FROM (
    SELECT 
        message,
        classification,
        confidence,
        source,
        severity,
        row_number() OVER (PARTITION BY classification ORDER BY confidence DESC) AS rn
    FROM sentinellm.classified_logs
    WHERE timestamp >= now() - INTERVAL 30 DAY
      AND confidence >= 0.75
      AND message != ''
) ranked
WHERE rn <= 10000  -- Max 10k samples per class
ORDER BY rand();

-- Export high-confidence labeled data
SELECT 
    message,
    classification,
    confidence,
    severity,
    category,
    subcategory,
    source
FROM sentinellm.classified_logs
WHERE timestamp >= now() - INTERVAL 30 DAY
  AND confidence >= 0.85
ORDER BY rand()
LIMIT 50000
FORMAT CSVWithNames;

-- =============================================================================
-- 9. PERFORMANCE METRICS
-- =============================================================================

-- Storage statistics
SELECT 
    table,
    sum(rows) AS total_rows,
    formatReadableSize(sum(bytes)) AS total_size,
    formatReadableSize(sum(bytes) / sum(rows)) AS avg_row_size
FROM system.parts
WHERE database = 'sentinellm'
  AND active = 1
GROUP BY table
ORDER BY total_rows DESC;

-- Query performance analysis
SELECT 
    type,
    query,
    event_time,
    query_duration_ms,
    read_rows,
    formatReadableSize(read_bytes) AS read_size
FROM system.query_log
WHERE database = 'sentinellm'
  AND event_time >= now() - INTERVAL 1 HOUR
  AND type = 'QueryFinish'
ORDER BY query_duration_ms DESC
LIMIT 10;

-- =============================================================================
-- 10. REAL-TIME ALERTING QUERIES
-- =============================================================================

-- Current error spike detection
WITH current_rate AS (
    SELECT count() AS current_errors
    FROM sentinellm.classified_logs
    WHERE classification IN ('error', 'critical')
      AND timestamp >= now() - INTERVAL 5 MINUTE
),
baseline AS (
    SELECT avg(error_count) AS avg_errors, stddevPop(error_count) AS stddev
    FROM (
        SELECT 
            toStartOf5Minute(timestamp) AS window,
            count() AS error_count
        FROM sentinellm.classified_logs
        WHERE classification IN ('error', 'critical')
          AND timestamp >= now() - INTERVAL 1 HOUR
          AND timestamp < now() - INTERVAL 5 MINUTE
        GROUP BY window
    )
)
SELECT 
    c.current_errors,
    b.avg_errors,
    b.stddev,
    (c.current_errors - b.avg_errors) / b.stddev AS z_score,
    multiIf(
        (c.current_errors - b.avg_errors) / b.stddev > 3, 'CRITICAL: Major spike',
        (c.current_errors - b.avg_errors) / b.stddev > 2, 'WARNING: Spike detected',
        'NORMAL'
    ) AS alert_level
FROM current_rate c
CROSS JOIN baseline b;
