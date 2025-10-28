-- ============================================================================
-- CLICKHOUSE HYBRID ARCHITECTURE SCHEMA
-- ============================================================================
-- Purpose: Historical storage + ML training alongside VictoriaMetrics real-time
-- Strategy: Dual-write to both ClickHouse (history) and VictoriaMetrics (real-time)
-- ============================================================================

-- Create database if not exists
CREATE DATABASE IF NOT EXISTS sentinellm;

-- ============================================================================
-- TABLE 1: raw_logs (Store ALL incoming logs)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sentinellm.raw_logs
(
    timestamp DateTime64(3),
    log_id String,
    message String,
    source String,
    level String,
    service String,
    host String,
    environment String,
    labels Map(String, String),
    raw_data String,
    ingested_at DateTime DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, source, service)
TTL timestamp + INTERVAL 6 MONTH
SETTINGS index_granularity = 8192;

-- Index for fast log_id lookups
ALTER TABLE sentinellm.raw_logs ADD INDEX idx_log_id log_id TYPE bloom_filter(0.01) GRANULARITY 1;

-- Index for message text search
ALTER TABLE sentinellm.raw_logs ADD INDEX idx_message message TYPE tokenbf_v1(32768, 3, 0) GRANULARITY 1;

-- ============================================================================
-- TABLE 2: classified_logs (Store ML predictions)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sentinellm.classified_logs
(
    timestamp DateTime64(3),
    log_id String,
    message String,
    source String,
    classification String,
    confidence Float32,
    model_version String,
    is_anomaly UInt8,
    anomaly_score Float32,
    severity String,
    category String,
    subcategory String,
    predicted_at DateTime DEFAULT now(),
    features Map(String, Float32)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, classification, source)
TTL timestamp + INTERVAL 1 YEAR
SETTINGS index_granularity = 8192;

-- Index for classification lookups
ALTER TABLE sentinellm.classified_logs ADD INDEX idx_classification classification TYPE set(0) GRANULARITY 1;

-- ============================================================================
-- TABLE 3: model_training_data (Labeled data for retraining)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sentinellm.model_training_data
(
    timestamp DateTime64(3),
    log_id String,
    message String,
    source String,
    true_label String,
    predicted_label String,
    confidence Float32,
    is_correct UInt8,
    feedback_source String,
    labeled_at DateTime DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, true_label)
SETTINGS index_granularity = 8192;

-- ============================================================================
-- TABLE 4: anomalies (Detected anomalies)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sentinellm.anomalies
(
    timestamp DateTime64(3),
    log_id String,
    message String,
    source String,
    anomaly_type String,
    anomaly_score Float32,
    severity String,
    context String,
    related_logs Array(String),
    detected_at DateTime DEFAULT now()
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, anomaly_type, severity)
TTL timestamp + INTERVAL 2 YEAR
SETTINGS index_granularity = 8192;

-- ============================================================================
-- TABLE 5: metrics_historical (For ML feature engineering)
-- ============================================================================
-- Note: VictoriaMetrics handles real-time, this is for historical analysis
CREATE TABLE IF NOT EXISTS sentinellm.metrics_historical
(
    timestamp DateTime,
    metric_name String,
    metric_value Float64,
    source String,
    service String,
    labels Map(String, String)
)
ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, metric_name, source)
TTL timestamp + INTERVAL 3 MONTH
SETTINGS index_granularity = 8192;

-- ============================================================================
-- TABLE 6: ml_model_metadata (Track model versions)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sentinellm.ml_model_metadata
(
    model_id String,
    model_name String,
    model_version String,
    trained_at DateTime,
    training_samples UInt64,
    accuracy Float32,
    precision Float32,
    recall Float32,
    f1_score Float32,
    training_duration_sec Float32,
    hyperparameters Map(String, String),
    deployed_at DateTime,
    is_active UInt8
)
ENGINE = ReplacingMergeTree(deployed_at)
ORDER BY (model_id, model_version)
SETTINGS index_granularity = 8192;

-- ============================================================================
-- MATERIALIZED VIEWS: Auto-aggregations for analytics
-- ============================================================================

-- Hourly log statistics
CREATE MATERIALIZED VIEW IF NOT EXISTS sentinellm.logs_hourly_stats
ENGINE = SummingMergeTree()
PARTITION BY toYYYYMM(hour)
ORDER BY (hour, source, classification)
AS SELECT
    toStartOfHour(timestamp) AS hour,
    source,
    classification,
    count() AS log_count,
    avg(confidence) AS avg_confidence,
    countIf(is_anomaly = 1) AS anomaly_count,
    countIf(severity = 'critical') AS critical_count,
    countIf(severity = 'error') AS error_count,
    countIf(severity = 'warning') AS warning_count
FROM sentinellm.classified_logs
GROUP BY hour, source, classification;

-- Daily error patterns
CREATE MATERIALIZED VIEW IF NOT EXISTS sentinellm.daily_error_patterns
ENGINE = AggregatingMergeTree()
PARTITION BY toYYYYMM(day)
ORDER BY (day, classification, source)
AS SELECT
    toDate(timestamp) AS day,
    classification,
    source,
    count() AS occurrence_count,
    uniqState(log_id) AS unique_logs,
    topKState(10)(message) AS top_messages,
    avgState(confidence) AS avg_confidence
FROM sentinellm.classified_logs
WHERE classification IN ('error', 'critical', 'anomaly')
GROUP BY day, classification, source;

-- ============================================================================
-- DICTIONARIES: For fast lookups
-- ============================================================================

-- Create dictionary for source mappings (e.g., IP to service name)
CREATE DICTIONARY IF NOT EXISTS sentinellm.source_metadata
(
    source String,
    service_name String,
    environment String,
    region String
)
PRIMARY KEY source
SOURCE(CLICKHOUSE(
    HOST 'localhost'
    PORT 9000
    USER 'default'
    TABLE 'source_metadata_table'
    DB 'sentinellm'
))
LAYOUT(HASHED())
LIFETIME(3600);

-- ============================================================================
-- USEFUL QUERIES FOR ML TRAINING
-- ============================================================================

-- Query 1: Get balanced training dataset
-- SELECT 
--     message, 
--     classification AS label,
--     confidence,
--     source
-- FROM sentinellm.classified_logs
-- WHERE timestamp > now() - INTERVAL 30 DAY
--   AND confidence > 0.7
-- ORDER BY rand()
-- LIMIT 100000;

-- Query 2: Get error patterns for Qwen context
-- SELECT 
--     classification,
--     groupArray(10)(message) AS example_messages,
--     count() AS frequency
-- FROM sentinellm.classified_logs
-- WHERE timestamp > now() - INTERVAL 7 DAY
-- GROUP BY classification
-- ORDER BY frequency DESC;

-- Query 3: Get similar logs for context injection
-- SELECT 
--     message,
--     classification,
--     confidence,
--     timestamp
-- FROM sentinellm.classified_logs
-- WHERE ngramDistance(message, {target_message}) < 0.3
-- ORDER BY timestamp DESC
-- LIMIT 10;

-- Query 4: Model performance over time
-- SELECT 
--     toDate(timestamp) AS day,
--     model_version,
--     avg(confidence) AS avg_confidence,
--     countIf(is_anomaly = 1) / count() AS anomaly_rate
-- FROM sentinellm.classified_logs
-- GROUP BY day, model_version
-- ORDER BY day DESC;

-- ============================================================================
-- INDEXES FOR PERFORMANCE
-- ============================================================================

-- Full-text search on messages (for similar log lookup)
ALTER TABLE sentinellm.raw_logs ADD INDEX idx_message_fts message TYPE ngrambf_v1(4, 256, 2, 0) GRANULARITY 1;
ALTER TABLE sentinellm.classified_logs ADD INDEX idx_message_fts message TYPE ngrambf_v1(4, 256, 2, 0) GRANULARITY 1;

-- ============================================================================
-- GRANTS (Security)
-- ============================================================================

-- Create readonly user for analytics
-- CREATE USER IF NOT EXISTS analytics_readonly IDENTIFIED BY 'analytics_password';
-- GRANT SELECT ON sentinellm.* TO analytics_readonly;

-- Create writer user for ingestion
-- CREATE USER IF NOT EXISTS log_writer IDENTIFIED BY 'writer_password';
-- GRANT INSERT ON sentinellm.raw_logs TO log_writer;
-- GRANT INSERT ON sentinellm.classified_logs TO log_writer;
-- GRANT INSERT ON sentinellm.metrics_historical TO log_writer;
