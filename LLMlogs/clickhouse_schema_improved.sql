-- ============================================
-- IMPROVED CLICKHOUSE SCHEMA FOR SENTINELLLM
-- ============================================
-- This schema implements:
-- 1. MergeTree for logs (raw + classified)
-- 2. SummingMergeTree for metrics (auto-aggregation)
-- 3. Materialized views for automatic metric generation
-- 4. Optimized indices for fast queries
-- ============================================

-- Drop existing tables (if migrating)
DROP TABLE IF EXISTS metrics_from_logs_mv;
DROP TABLE IF EXISTS incidents_mv;
DROP TABLE IF EXISTS error_rate_mv;
DROP TABLE IF EXISTS metrics;
DROP TABLE IF EXISTS classified_logs;
DROP TABLE IF EXISTS raw_logs;
DROP TABLE IF EXISTS anomalies;

-- ============================================
-- 1. RAW LOGS TABLE (MergeTree)
-- ============================================
-- Stores all incoming logs in raw format
-- Fast ingestion, partitioned by month, 2-year retention

CREATE TABLE raw_logs (
    timestamp DateTime64(3),
    message String,
    source LowCardinality(String),
    level LowCardinality(String),
    service LowCardinality(String),
    host LowCardinality(String),
    metadata String,  -- JSON metadata
    
    -- Optimization: Token bloom filter for message search
    INDEX message_idx message TYPE tokenbf_v1(32768, 3, 0) GRANULARITY 1
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, source, level)
TTL timestamp + INTERVAL 2 YEAR
SETTINGS index_granularity = 8192;

-- ============================================
-- 2. CLASSIFIED LOGS TABLE (MergeTree)
-- ============================================
-- Stores AI classification results
-- Links to raw_logs, includes confidence and features

CREATE TABLE classified_logs (
    timestamp DateTime64(3),
    raw_log_hash String,  -- Hash of raw log for deduplication
    message String,  -- Denormalized for fast access
    source LowCardinality(String),
    
    -- Classification results
    classification LowCardinality(String),  -- normal, incident, preventive_action
    confidence Float32,
    severity LowCardinality(String),  -- low, medium, high, critical
    
    -- Model metadata
    model_version LowCardinality(String),
    classified_at DateTime64(3),
    
    -- AI suggestions
    suggestions String,
    root_cause String,
    recommended_action String,
    
    -- Feature vector for explainability (Map type)
    features Map(String, Float32),
    
    -- Optimization indices
    INDEX class_idx classification TYPE set(10) GRANULARITY 1,
    INDEX severity_idx severity TYPE set(5) GRANULARITY 1
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, classification, severity)
TTL timestamp + INTERVAL 2 YEAR
SETTINGS index_granularity = 8192;

-- ============================================
-- 3. METRICS TABLE (SummingMergeTree) ⭐ NEW!
-- ============================================
-- Auto-aggregates metrics with same keys
-- Replaces VictoriaMetrics for unified storage

CREATE TABLE metrics (
    timestamp DateTime,  -- Rounded to minute/hour
    metric_name LowCardinality(String),
    source LowCardinality(String),
    service LowCardinality(String),
    
    -- Metric value (will be auto-summed)
    value Float64,
    
    -- Additional tags as Map
    tags Map(String, String)
) ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (metric_name, source, service, timestamp)
TTL timestamp + INTERVAL 1 YEAR
SETTINGS index_granularity = 8192;

-- ============================================
-- 4. ANOMALIES TABLE (MergeTree)
-- ============================================
-- Stores detected anomalies with scores

CREATE TABLE anomalies (
    timestamp DateTime64(3),
    source LowCardinality(String),
    service LowCardinality(String),
    
    -- Anomaly details
    anomaly_type LowCardinality(String),  -- spike, drop, pattern, outlier
    anomaly_score Float32,
    severity LowCardinality(String),
    
    -- Context
    baseline_value Float64,
    actual_value Float64,
    deviation_percent Float32,
    
    -- AI analysis
    description String,
    suggested_action String,
    
    -- Metadata
    detector_version LowCardinality(String),
    detected_at DateTime64(3),
    
    INDEX severity_idx severity TYPE set(5) GRANULARITY 1
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, severity, source)
TTL timestamp + INTERVAL 1 YEAR
SETTINGS index_granularity = 8192;

-- ============================================
-- 5. MATERIALIZED VIEWS FOR AUTO-AGGREGATION
-- ============================================
-- These views automatically generate metrics from logs

-- 5.1. Log Count Metrics (per minute)
CREATE MATERIALIZED VIEW metrics_from_logs_mv
TO metrics
AS SELECT
    toStartOfMinute(timestamp) as timestamp,
    'log_count' as metric_name,
    source,
    service,
    count() as value,
    map('level', level) as tags
FROM raw_logs
GROUP BY timestamp, source, service, level;

-- 5.2. Incident Count Metrics (per minute)
CREATE MATERIALIZED VIEW incidents_mv
TO metrics
AS SELECT
    toStartOfMinute(timestamp) as timestamp,
    'incident_count' as metric_name,
    source,
    service,
    countIf(classification = 'incident') as value,
    map('severity', severity) as tags
FROM classified_logs
GROUP BY timestamp, source, service, severity;

-- 5.3. Error Rate Metrics (per minute)
CREATE MATERIALIZED VIEW error_rate_mv
TO metrics
AS SELECT
    toStartOfMinute(timestamp) as timestamp,
    'error_rate' as metric_name,
    source,
    service,
    countIf(level IN ('ERROR', 'CRITICAL')) / count() as value,
    map() as tags
FROM raw_logs
GROUP BY timestamp, source, service;

-- 5.4. Anomaly Count Metrics (per minute)
CREATE MATERIALIZED VIEW anomaly_count_mv
TO metrics
AS SELECT
    toStartOfMinute(timestamp) as timestamp,
    'anomaly_count' as metric_name,
    source,
    service,
    count() as value,
    map('type', anomaly_type, 'severity', severity) as tags
FROM anomalies
GROUP BY timestamp, source, service, anomaly_type, severity;

-- ============================================
-- 6. QUERY OPTIMIZATION INDICES
-- ============================================

-- Index for fast classification queries
-- (Already created inline above)

-- ============================================
-- 7. EXAMPLE QUERIES
-- ============================================

-- Get log count by source (last hour)
-- SELECT source, count() FROM raw_logs 
-- WHERE timestamp >= now() - INTERVAL 1 HOUR 
-- GROUP BY source;

-- Get incident trends (last 24 hours)
-- SELECT toStartOfHour(timestamp) as hour, count() 
-- FROM classified_logs 
-- WHERE classification = 'incident' 
--   AND timestamp >= now() - INTERVAL 24 HOUR 
-- GROUP BY hour 
-- ORDER BY hour;

-- Get aggregated metrics (auto-summed by SummingMergeTree)
-- SELECT metric_name, source, sum(value) 
-- FROM metrics 
-- WHERE timestamp >= now() - INTERVAL 1 HOUR 
-- GROUP BY metric_name, source;

-- Find top error sources
-- SELECT source, count() as error_count 
-- FROM raw_logs 
-- WHERE level = 'ERROR' 
--   AND timestamp >= now() - INTERVAL 1 HOUR 
-- GROUP BY source 
-- ORDER BY error_count DESC 
-- LIMIT 10;

-- Get classification accuracy (confidence distribution)
-- SELECT 
--   quantile(0.5)(confidence) as median_confidence,
--   quantile(0.95)(confidence) as p95_confidence,
--   avg(confidence) as avg_confidence
-- FROM classified_logs
-- WHERE timestamp >= now() - INTERVAL 1 DAY;

-- ============================================
-- 8. PERFORMANCE TUNING TIPS
-- ============================================

-- For high write throughput:
-- ALTER TABLE raw_logs MODIFY SETTING max_insert_block_size = 1048576;

-- For better compression:
-- ALTER TABLE raw_logs MODIFY SETTING min_compress_block_size = 65536;

-- For faster queries on recent data:
-- ALTER TABLE raw_logs ADD INDEX recent_idx toStartOfHour(timestamp) TYPE minmax GRANULARITY 1;

-- ============================================
-- NOTES:
-- ============================================
-- 1. SummingMergeTree auto-aggregates metrics with same ORDER BY key
-- 2. Materialized views insert into metrics table automatically
-- 3. No need for separate VictoriaMetrics!
-- 4. All queries can join logs + metrics + anomalies
-- 5. TTL automatically drops old data
-- 6. LowCardinality for string columns with low uniqueness
-- 7. Map type for flexible key-value storage
-- ============================================
