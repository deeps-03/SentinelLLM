-- ClickHouse SQL Query Examples for SentinelLLM
-- Advanced analytics queries for log analysis

-- ============================================================================
-- 1. INCIDENT ANALYSIS
-- ============================================================================

-- Get hourly incident counts
SELECT 
    toStartOfHour(timestamp) as hour,
    count() as incident_count,
    avg(confidence) as avg_confidence
FROM sentinel_logs.logs
WHERE classification = 'incident'
    AND timestamp >= now() - INTERVAL 24 HOUR
GROUP BY hour
ORDER BY hour DESC;

-- Top 20 most frequent error patterns
SELECT 
    substring(message, 1, 80) as error_pattern,
    count() as occurrences,
    groupArray(DISTINCT source) as affected_services,
    any(suggestions) as recommendation
FROM sentinel_logs.logs
WHERE classification = 'incident'
    AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY error_pattern
ORDER BY occurrences DESC
LIMIT 20;

-- Incident rate by service
SELECT 
    source,
    countIf(classification = 'incident') as incidents,
    count() as total_logs,
    (incidents * 100.0 / total_logs) as incident_rate_percent,
    avg(confidence) as avg_confidence
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 24 HOUR
GROUP BY source
HAVING incident_rate_percent > 5
ORDER BY incident_rate_percent DESC;


-- ============================================================================
-- 2. TEMPORAL ANALYSIS
-- ============================================================================

-- Daily log volume trend
SELECT 
    toDate(timestamp) as date,
    count() as total_logs,
    countIf(classification = 'incident') as incidents,
    countIf(classification = 'preventive_action') as warnings,
    countIf(classification = 'normal') as normal_logs
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 30 DAY
GROUP BY date
ORDER BY date DESC;

-- Hourly pattern analysis (find busy hours)
SELECT 
    toHour(timestamp) as hour_of_day,
    classification,
    count() as log_count,
    avg(confidence) as avg_confidence
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 7 DAY
GROUP BY hour_of_day, classification
ORDER BY hour_of_day, log_count DESC;

-- Day of week analysis
SELECT 
    toDayOfWeek(timestamp) as day_of_week,
    CASE day_of_week
        WHEN 1 THEN 'Monday'
        WHEN 2 THEN 'Tuesday'
        WHEN 3 THEN 'Wednesday'
        WHEN 4 THEN 'Thursday'
        WHEN 5 THEN 'Friday'
        WHEN 6 THEN 'Saturday'
        WHEN 7 THEN 'Sunday'
    END as day_name,
    count() as total_logs,
    countIf(classification = 'incident') as incidents
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 30 DAY
GROUP BY day_of_week
ORDER BY day_of_week;


-- ============================================================================
-- 3. ANOMALY DETECTION QUERIES
-- ============================================================================

-- Recent high-severity anomalies
SELECT 
    timestamp,
    anomaly_type,
    message,
    score,
    severity,
    source
FROM sentinel_logs.anomalies
WHERE timestamp >= now() - INTERVAL 24 HOUR
    AND severity IN ('high', 'critical')
ORDER BY score DESC, timestamp DESC
LIMIT 50;

-- Anomaly frequency by type
SELECT 
    anomaly_type,
    count() as occurrences,
    avg(score) as avg_score,
    max(score) as max_score,
    groupArray(DISTINCT severity) as severities
FROM sentinel_logs.anomalies
WHERE timestamp >= now() - INTERVAL 7 DAY
GROUP BY anomaly_type
ORDER BY occurrences DESC;

-- Recurring anomaly patterns
SELECT 
    substring(message, 1, 100) as pattern,
    count() as occurrences,
    avg(score) as avg_score,
    min(timestamp) as first_seen,
    max(timestamp) as last_seen,
    dateDiff('hour', first_seen, last_seen) as duration_hours
FROM sentinel_logs.anomalies
WHERE timestamp >= now() - INTERVAL 30 DAY
GROUP BY pattern
HAVING occurrences >= 5
ORDER BY occurrences DESC
LIMIT 25;


-- ============================================================================
-- 4. SERVICE HEALTH MONITORING
-- ============================================================================

-- Current service health status
SELECT 
    source,
    count() as total_logs_1h,
    countIf(classification = 'incident') as incidents_1h,
    countIf(classification = 'preventive_action') as warnings_1h,
    avg(confidence) as avg_confidence,
    max(timestamp) as last_log_time
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 1 HOUR
GROUP BY source
ORDER BY incidents_1h DESC, source;

-- Service uptime/activity tracking
SELECT 
    source,
    min(timestamp) as first_seen,
    max(timestamp) as last_seen,
    dateDiff('hour', first_seen, last_seen) as active_hours,
    count() as total_logs,
    countIf(classification = 'incident') as total_incidents
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 7 DAY
GROUP BY source
ORDER BY last_seen DESC;

-- Compare service behavior (current vs historical)
WITH current_period AS (
    SELECT 
        source,
        count() as current_logs,
        countIf(classification = 'incident') as current_incidents
    FROM sentinel_logs.logs
    WHERE timestamp >= now() - INTERVAL 1 HOUR
    GROUP BY source
),
historical_period AS (
    SELECT 
        source,
        avg(hour_logs) as avg_historical_logs,
        avg(hour_incidents) as avg_historical_incidents
    FROM (
        SELECT 
            source,
            toStartOfHour(timestamp) as hour,
            count() as hour_logs,
            countIf(classification = 'incident') as hour_incidents
        FROM sentinel_logs.logs
        WHERE timestamp >= now() - INTERVAL 7 DAY
            AND timestamp < now() - INTERVAL 1 HOUR
        GROUP BY source, hour
    )
    GROUP BY source
)
SELECT 
    c.source,
    c.current_logs,
    h.avg_historical_logs,
    (c.current_logs - h.avg_historical_logs) / h.avg_historical_logs * 100 as percent_change_logs,
    c.current_incidents,
    h.avg_historical_incidents,
    (c.current_incidents - h.avg_historical_incidents) as incident_deviation
FROM current_period c
INNER JOIN historical_period h ON c.source = h.source
WHERE h.avg_historical_logs > 0
ORDER BY abs(percent_change_logs) DESC;


-- ============================================================================
-- 5. CONFIDENCE ANALYSIS
-- ============================================================================

-- Classification confidence distribution
SELECT 
    classification,
    count() as total,
    avg(confidence) as avg_confidence,
    quantile(0.25)(confidence) as q25_confidence,
    quantile(0.50)(confidence) as median_confidence,
    quantile(0.75)(confidence) as q75_confidence,
    quantile(0.95)(confidence) as q95_confidence
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 7 DAY
    AND confidence > 0
GROUP BY classification;

-- Low confidence predictions (may need review)
SELECT 
    timestamp,
    message,
    classification,
    confidence,
    source
FROM sentinel_logs.logs
WHERE confidence < 0.5
    AND confidence > 0
    AND timestamp >= now() - INTERVAL 24 HOUR
ORDER BY confidence ASC
LIMIT 100;

-- Confidence trend over time
SELECT 
    toDate(timestamp) as date,
    classification,
    avg(confidence) as avg_confidence,
    count() as sample_count
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 30 DAY
    AND confidence > 0
GROUP BY date, classification
ORDER BY date DESC, classification;


-- ============================================================================
-- 6. SUGGESTION ANALYSIS
-- ============================================================================

-- Most common AI suggestions
SELECT 
    substring(suggestions, 1, 100) as suggestion,
    count() as times_provided,
    classification,
    avg(confidence) as avg_confidence
FROM sentinel_logs.logs
WHERE suggestions != ''
    AND timestamp >= now() - INTERVAL 30 DAY
GROUP BY suggestion, classification
HAVING times_provided > 3
ORDER BY times_provided DESC
LIMIT 30;

-- Suggestions for critical incidents
SELECT 
    timestamp,
    substring(message, 1, 80) as incident,
    suggestions,
    source
FROM sentinel_logs.logs
WHERE classification = 'incident'
    AND suggestions != ''
    AND timestamp >= now() - INTERVAL 24 HOUR
ORDER BY timestamp DESC
LIMIT 50;


-- ============================================================================
-- 7. PERFORMANCE AND STORAGE QUERIES
-- ============================================================================

-- Table size and compression statistics
SELECT 
    table,
    sum(rows) as total_rows,
    formatReadableSize(sum(bytes_on_disk)) as size_on_disk,
    formatReadableSize(sum(data_uncompressed_bytes)) as uncompressed_size,
    round(sum(data_uncompressed_bytes) / sum(data_compressed_bytes), 2) as compression_ratio
FROM system.parts
WHERE database = 'sentinel_logs'
    AND active
GROUP BY table;

-- Query performance (from query log)
SELECT 
    query_duration_ms / 1000 as duration_seconds,
    read_rows,
    formatReadableSize(read_bytes) as data_read,
    substring(query, 1, 100) as query_preview,
    event_time
FROM system.query_log
WHERE type = 'QueryFinish'
    AND database = 'sentinel_logs'
    AND event_time >= now() - INTERVAL 1 HOUR
ORDER BY query_duration_ms DESC
LIMIT 20;

-- Partition statistics
SELECT 
    partition,
    count() as parts_count,
    sum(rows) as total_rows,
    formatReadableSize(sum(bytes_on_disk)) as size
FROM system.parts
WHERE database = 'sentinel_logs'
    AND table = 'logs'
    AND active
GROUP BY partition
ORDER BY partition DESC;


-- ============================================================================
-- 8. ADVANCED ANALYTICS
-- ============================================================================

-- Moving average of incident rate
SELECT 
    hour,
    incident_count,
    avg(incident_count) OVER (ORDER BY hour ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) as moving_avg_7h
FROM (
    SELECT 
        toStartOfHour(timestamp) as hour,
        countIf(classification = 'incident') as incident_count
    FROM sentinel_logs.logs
    WHERE timestamp >= now() - INTERVAL 7 DAY
    GROUP BY hour
)
ORDER BY hour DESC;

-- Correlation between log volume and incidents
SELECT 
    hour,
    total_logs,
    incidents,
    (incidents * 100.0 / total_logs) as incident_rate,
    avg(incident_rate) OVER (ORDER BY hour ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) as daily_avg_rate
FROM (
    SELECT 
        toStartOfHour(timestamp) as hour,
        count() as total_logs,
        countIf(classification = 'incident') as incidents
    FROM sentinel_logs.logs
    WHERE timestamp >= now() - INTERVAL 7 DAY
    GROUP BY hour
)
ORDER BY hour DESC;

-- Time between incidents by source
WITH incident_times AS (
    SELECT 
        source,
        timestamp,
        lagInFrame(timestamp) OVER (PARTITION BY source ORDER BY timestamp) as prev_timestamp
    FROM sentinel_logs.logs
    WHERE classification = 'incident'
        AND timestamp >= now() - INTERVAL 7 DAY
)
SELECT 
    source,
    count() as incident_count,
    avg(dateDiff('minute', prev_timestamp, timestamp)) as avg_minutes_between,
    min(dateDiff('minute', prev_timestamp, timestamp)) as min_minutes_between,
    max(dateDiff('minute', prev_timestamp, timestamp)) as max_minutes_between
FROM incident_times
WHERE prev_timestamp != toDateTime(0)
GROUP BY source
HAVING incident_count > 1
ORDER BY avg_minutes_between ASC;


-- ============================================================================
-- 9. DATA EXPORT QUERIES
-- ============================================================================

-- Export training dataset
SELECT 
    timestamp,
    message,
    classification,
    source,
    level,
    confidence,
    toHour(timestamp) as hour_of_day,
    toDayOfWeek(timestamp) as day_of_week
FROM sentinel_logs.logs
WHERE timestamp >= now() - INTERVAL 90 DAY
    AND classification != ''
    AND message != ''
ORDER BY timestamp DESC
LIMIT 1000000
FORMAT CSVWithNames;

-- Export anomaly dataset
SELECT 
    timestamp,
    anomaly_type,
    message,
    score,
    severity,
    source,
    details
FROM sentinel_logs.anomalies
WHERE timestamp >= now() - INTERVAL 30 DAY
ORDER BY timestamp DESC
FORMAT CSVWithNames;


-- ============================================================================
-- 10. CLEANUP AND MAINTENANCE
-- ============================================================================

-- Delete old partitions (older than 1 year)
ALTER TABLE sentinel_logs.logs DROP PARTITION '202401';
ALTER TABLE sentinel_logs.anomalies DROP PARTITION '202401';

-- Optimize tables (merge small parts)
OPTIMIZE TABLE sentinel_logs.logs FINAL;
OPTIMIZE TABLE sentinel_logs.anomalies FINAL;

-- Check table health
SELECT 
    database,
    table,
    sum(rows) as total_rows,
    count() as total_parts,
    sum(bytes_on_disk) / 1024 / 1024 / 1024 as size_gb
FROM system.parts
WHERE database = 'sentinel_logs'
    AND active
GROUP BY database, table;
