# ClickHouse Integration for SentinelLLM

## 🚀 Overview

This guide covers the complete ClickHouse integration for SentinelLLM, enabling **long-term log storage**, **advanced analytics**, and **ML model training** on historical data.

### What ClickHouse Adds to SentinelLLM

```
┌─────────────────────────────────────────────────────────────┐
│                 BEFORE CLICKHOUSE                           │
├─────────────────────────────────────────────────────────────┤
│ ✅ Real-time log classification (Kafka)                    │
│ ✅ Metrics storage (VictoriaMetrics)                       │
│ ❌ No long-term log storage                                │
│ ❌ No historical analytics                                 │
│ ❌ Limited ML training data                                │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                 AFTER CLICKHOUSE                            │
├─────────────────────────────────────────────────────────────┤
│ ✅ Real-time log classification (Kafka)                    │
│ ✅ Metrics storage (VictoriaMetrics)                       │
│ ✅ Permanent log storage (ClickHouse - years of data)      │
│ ✅ Advanced SQL analytics (billions of rows in seconds)    │
│ ✅ ML training on historical data (millions of samples)    │
│ ✅ 10-100x data compression                                │
└─────────────────────────────────────────────────────────────┘
```

## 📊 Architecture

### Data Flow

```
AWS/Azure/Local Logs
        ↓
    Loki (Buffer)
        ↓
    Kafka (Stream)
        ↓
    ┌───────────────────────┐
    │                       │
    ↓                       ↓
AI Processing      ClickHouse Writer
    ↓                       ↓
VictoriaMetrics    ClickHouse Database
    ↓                       ↓
Grafana (Viz)      Analytics & ML Training
```

### Components

1. **ClickHouse Server**: Columnar database optimized for analytics
2. **ClickHouse Writer**: Kafka consumer that writes to ClickHouse
3. **ML Pipeline**: Training service using historical data
4. **Analytics Tools**: Python scripts and SQL queries

## 🔧 Installation & Setup

### Prerequisites

- Docker & Docker Compose
- 8GB RAM minimum (16GB recommended)
- 50GB disk space minimum

### Quick Start

1. **Start ClickHouse services**:
```bash
cd LLMlogs

# Start with ClickHouse profile
docker-compose --profile clickhouse up -d
```

2. **Verify ClickHouse is running**:
```bash
# Check ClickHouse health
docker exec -it sentinel-clickhouse clickhouse-client --query "SELECT 1"

# Check writer status
docker logs sentinel-clickhouse-writer
```

3. **Access ClickHouse**:
```bash
# Using clickhouse-client
docker exec -it sentinel-clickhouse clickhouse-client --database sentinel_logs

# Using HTTP interface
curl 'http://localhost:8123/?query=SELECT+count()+FROM+sentinel_logs.logs'
```

### Environment Variables

Add to your `.env` file:

```bash
# ClickHouse Configuration
CLICKHOUSE_HOST=clickhouse
CLICKHOUSE_PORT=9000
CLICKHOUSE_USER=default
CLICKHOUSE_PASSWORD=
CLICKHOUSE_DATABASE=sentinel_logs

# Writer Configuration
CLICKHOUSE_BATCH_SIZE=1000
CLICKHOUSE_FLUSH_INTERVAL=10
```

## 📚 Database Schema

### Logs Table

```sql
CREATE TABLE sentinel_logs.logs (
    timestamp DateTime64(3),           -- Log timestamp
    message String,                     -- Log message
    classification LowCardinality(String), -- incident/preventive_action/normal
    source LowCardinality(String),      -- Log source (service name)
    level LowCardinality(String),       -- Log level (info/warn/error)
    suggestions String,                 -- AI-generated suggestions
    confidence Float32,                 -- Classification confidence (0-1)
    source_topic LowCardinality(String), -- Kafka source topic
    classified_timestamp DateTime64(3), -- When log was classified
    metadata String                     -- Additional JSON metadata
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, classification, source)
TTL timestamp + INTERVAL 1 YEAR
```

### Anomalies Table

```sql
CREATE TABLE sentinel_logs.anomalies (
    timestamp DateTime64(3),
    anomaly_type LowCardinality(String),
    message String,
    score Float32,
    severity LowCardinality(String),
    source LowCardinality(String),
    details String,
    metrics String
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(timestamp)
ORDER BY (timestamp, anomaly_type, severity)
TTL timestamp + INTERVAL 1 YEAR
```

## 💻 Usage Examples

### 1. Run Analytics

```bash
# Activate virtual environment
source venv/bin/activate

# Install ClickHouse dependencies
pip install clickhouse-driver pandas

# Run analytics dashboard
python clickhouse_analytics.py
```

### 2. Train ML Models

```bash
# Run ML training pipeline
python clickhouse_ml_pipeline.py

# This will:
# - Fetch historical data from ClickHouse
# - Analyze patterns and anomalies
# - Train new XGBoost model
# - Export dataset for external use
```

### 3. Execute SQL Queries

```bash
# Interactive ClickHouse client
docker exec -it sentinel-clickhouse clickhouse-client --database sentinel_logs

# From SQL file
docker exec -i sentinel-clickhouse clickhouse-client --database sentinel_logs < clickhouse_queries.sql
```

### 4. Common Queries

**Get incident count by hour**:
```sql
SELECT 
    toStartOfHour(timestamp) as hour,
    count() as incidents
FROM logs
WHERE classification = 'incident'
    AND timestamp >= now() - INTERVAL 24 HOUR
GROUP BY hour
ORDER BY hour DESC;
```

**Top error patterns**:
```sql
SELECT 
    substring(message, 1, 100) as pattern,
    count() as occurrences,
    any(suggestions) as fix
FROM logs
WHERE classification = 'incident'
    AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY pattern
ORDER BY occurrences DESC
LIMIT 20;
```

**Service health dashboard**:
```sql
SELECT 
    source,
    count() as total_logs,
    countIf(classification = 'incident') as incidents,
    (incidents * 100.0 / total_logs) as incident_rate
FROM logs
WHERE timestamp >= now() - INTERVAL 1 HOUR
GROUP BY source
ORDER BY incident_rate DESC;
```

## 📈 Performance Optimization

### Storage Optimization

ClickHouse automatically:
- **Compresses data** 10-100x (LZ4 compression)
- **Partitions by month** for efficient queries
- **Auto-deletes old data** after 1 year (TTL)

### Query Performance

```sql
-- Use materialized views for common aggregations
CREATE MATERIALIZED VIEW logs_hourly_stats
ENGINE = SummingMergeTree()
ORDER BY (hour, classification, source)
AS SELECT
    toStartOfHour(timestamp) as hour,
    classification,
    source,
    count() as log_count,
    avg(confidence) as avg_confidence
FROM logs
GROUP BY hour, classification, source;
```

### Batch Inserts

The writer service automatically batches inserts:
- **Batch size**: 1000 logs (configurable)
- **Flush interval**: 10 seconds (configurable)
- **Compression**: Enabled for network transfer

## 🔍 Monitoring

### ClickHouse Metrics

```sql
-- Table sizes
SELECT 
    table,
    formatReadableSize(sum(bytes_on_disk)) as size
FROM system.parts
WHERE database = 'sentinel_logs' AND active
GROUP BY table;

-- Compression ratio
SELECT 
    sum(data_uncompressed_bytes) / sum(data_compressed_bytes) as ratio
FROM system.parts
WHERE database = 'sentinel_logs' AND active;

-- Query performance
SELECT 
    query_duration_ms,
    read_rows,
    substring(query, 1, 100) as query_preview
FROM system.query_log
WHERE type = 'QueryFinish'
ORDER BY query_duration_ms DESC
LIMIT 10;
```

### Writer Service Logs

```bash
# View writer logs
docker logs -f sentinel-clickhouse-writer

# Expected output:
# ✅ Connected to ClickHouse
# ✅ Wrote 1000 logs to ClickHouse (total: 50000)
# 📊 Statistics - Logs: 50000, Rate: 156.2 logs/sec
```

## 🎓 ML Training Workflow

### 1. Fetch Historical Data

```python
from clickhouse_ml_pipeline import ClickHouseMLPipeline

pipeline = ClickHouseMLPipeline()

# Fetch last 90 days of data
df = pipeline.fetch_training_data(days=90, limit=500000)

# Output:
# ✅ Fetched 345,678 rows
# Classification distribution:
#   normal              245,123
#   incident             65,432
#   preventive_action    35,123
```

### 2. Analyze Patterns

```python
# Find recurring anomalies
anomalies = pipeline.get_anomaly_patterns(days=30)

# Get temporal statistics
stats = pipeline.get_temporal_statistics(days=7)

# Analyze service health
health = pipeline.get_service_health_metrics(days=7)
```

### 3. Train New Model

```python
# Train XGBoost on historical data
metrics = pipeline.train_xgboost_model(df, output_dir='./models')

# Output:
# ✅ Training accuracy: 0.9567
# ✅ Test accuracy: 0.9432
# 💾 Models saved to ./models/
```

### 4. Export Dataset

```python
# Export for external ML frameworks
pipeline.export_dataset_for_external_training(
    output_file='training_data.csv',
    days=90,
    limit=1000000
)
```

## 🛠️ Troubleshooting

### ClickHouse Won't Start

```bash
# Check logs
docker logs sentinel-clickhouse

# Common issues:
# - Insufficient memory (need 4GB minimum)
# - Port 8123 or 9000 already in use
# - Config file syntax errors

# Fix: Increase Docker memory
# Docker Desktop → Settings → Resources → Memory: 8GB
```

### Writer Service Errors

```bash
# Check writer logs
docker logs sentinel-clickhouse-writer

# Common issues:
# - "Failed to connect to ClickHouse" → Check if ClickHouse is running
# - "Failed to connect to Kafka" → Check if Kafka is running
# - "Permission denied" → Check ClickHouse user permissions

# Restart writer
docker-compose restart clickhouse-writer
```

### Slow Queries

```sql
-- Check if tables need optimization
SELECT 
    table,
    count() as parts_count
FROM system.parts
WHERE database = 'sentinel_logs' AND active
GROUP BY table;

-- If parts_count > 100, optimize tables
OPTIMIZE TABLE logs FINAL;
OPTIMIZE TABLE anomalies FINAL;
```

## 📊 Advanced Features

### Custom Analytics

Create custom analytics scripts:

```python
from clickhouse_driver import Client

client = Client(host='localhost', database='sentinel_logs')

# Custom query
results = client.execute('''
    SELECT 
        source,
        count() as error_count
    FROM logs
    WHERE classification = 'incident'
        AND timestamp >= now() - INTERVAL 1 DAY
    GROUP BY source
    ORDER BY error_count DESC
''')

for source, count in results:
    print(f"{source}: {count} errors")
```

### Grafana Integration

Add ClickHouse as a Grafana data source:

1. Install ClickHouse plugin in Grafana
2. Add data source: http://clickhouse:8123
3. Database: `sentinel_logs`
4. Create dashboards with SQL queries

### Data Retention Policies

```sql
-- Change TTL to 2 years
ALTER TABLE logs MODIFY TTL timestamp + INTERVAL 2 YEAR;

-- Remove TTL (keep forever)
ALTER TABLE logs REMOVE TTL;

-- Manual cleanup of old partitions
ALTER TABLE logs DROP PARTITION '202301';
```

## 🚀 Production Deployment

### Resource Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| CPU | 4 cores | 8 cores |
| RAM | 8 GB | 16 GB |
| Disk | 50 GB | 500 GB SSD |
| Network | 100 Mbps | 1 Gbps |

### Scaling

**Horizontal Scaling** (Distributed ClickHouse):
- Multiple ClickHouse nodes
- Sharded tables for massive datasets
- Replication for high availability

**Vertical Scaling**:
```yaml
# In docker-compose.yml
clickhouse:
  deploy:
    resources:
      limits:
        cpus: '8'
        memory: 32G
      reservations:
        cpus: '4'
        memory: 16G
```

### Backup & Recovery

```bash
# Backup ClickHouse data
docker run --rm --volumes-from sentinel-clickhouse -v $(pwd):/backup \
  alpine tar czf /backup/clickhouse-backup.tar.gz /var/lib/clickhouse

# Restore
docker run --rm --volumes-from sentinel-clickhouse -v $(pwd):/backup \
  alpine sh -c "cd /var/lib/clickhouse && tar xzf /backup/clickhouse-backup.tar.gz --strip 3"
```

## 📚 Resources

- [ClickHouse Documentation](https://clickhouse.com/docs)
- [ClickHouse SQL Reference](https://clickhouse.com/docs/en/sql-reference)
- [Performance Optimization Guide](https://clickhouse.com/docs/en/operations/performance)

## ✅ Success Checklist

- [ ] ClickHouse server running and healthy
- [ ] Writer service consuming from Kafka
- [ ] Logs appearing in ClickHouse tables
- [ ] Analytics queries returning results
- [ ] ML pipeline successfully trained model
- [ ] Grafana dashboards showing ClickHouse data

## 🎉 Next Steps

1. **Generate Training Data**: Run log producers for a few hours
2. **Explore Analytics**: Run `clickhouse_analytics.py`
3. **Train Models**: Execute `clickhouse_ml_pipeline.py`
4. **Create Dashboards**: Build Grafana visualizations
5. **Set Alerts**: Configure anomaly detection rules

---

**Need Help?** Check the troubleshooting section or review the example queries in `clickhouse_queries.sql`.
