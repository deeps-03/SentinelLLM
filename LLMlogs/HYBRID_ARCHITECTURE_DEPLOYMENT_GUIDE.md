# 🚀 SentinelLLM Hybrid Architecture - Deployment Guide

## 📋 Table of Contents
1. [Architecture Overview](#architecture-overview)
2. [What's New](#whats-new)
3. [Prerequisites](#prerequisites)
4. [Quick Start](#quick-start)
5. [Deployment Profiles](#deployment-profiles)
6. [Configuration](#configuration)
7. [Training Models](#training-models)
8. [Monitoring & Analytics](#monitoring--analytics)
9. [Troubleshooting](#troubleshooting)
10. [Migration Guide](#migration-guide)

---

## 🏗️ Architecture Overview

### Hybrid Architecture Strategy

```
┌─────────────────────────────────────────────────────────────────┐
│                     INGESTION LAYER                              │
│  AWS/Azure/Local Logs → Loki → Kafka (raw-logs)                │
└──────────────────┬──────────────────────────────────────────────┘
                   │
                   ├─────────────────┬─────────────────┐
                   ▼                 ▼                 ▼
         ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
         │  CLICKHOUSE  │  │     QWEN     │  │  VICTORIA    │
         │  (Historical)│  │   (w/ RAG)   │  │  METRICS     │
         │              │  │              │  │  (Real-time) │
         │ • Raw logs   │  │ • Context    │  │              │
         │ • Classified │  │   injection  │  │ • Metrics    │
         │ • Training   │  │ • Enhanced   │  │ • Alerting   │
         │   data       │  │   accuracy   │  │              │
         └──────┬───────┘  └──────┬───────┘  └──────┬───────┘
                │                 │                 │
                └─────────────────┼─────────────────┘
                                  ▼
                            ┌──────────┐
                            │ GRAFANA  │
                            │ (Viz)    │
                            └──────────┘
```

### Key Components

| Component | Purpose | Storage | Best For |
|-----------|---------|---------|----------|
| **VictoriaMetrics** | Real-time metrics | In-memory + disk | Live dashboards, alerting |
| **ClickHouse** | Historical analytics | Columnar database | ML training, complex queries |
| **Qwen + RAG** | Log classification | N/A | Better predictions with context |
| **Grafana** | Visualization | N/A | Real-time monitoring |

---

## 🆕 What's New

### Improvements Over Previous Architecture

| Feature | Before | After | Benefit |
|---------|--------|-------|---------|
| **Historical Storage** | None | ClickHouse | ✅ Long-term analysis |
| **ML Training** | Manual | Automated from ClickHouse | ✅ Continuous improvement |
| **Qwen Context** | No context | RAG with historical logs | ✅ 20-30% better accuracy |
| **Analytics** | Basic metrics | Complex SQL queries | ✅ Deep insights |
| **Real-time** | VictoriaMetrics | Still VictoriaMetrics | ✅ No degradation |
| **Visualization** | Grafana only | Grafana + SQL | ✅ More flexibility |

### New Services

1. **hybrid-log-consumer** - Writes to both ClickHouse AND VictoriaMetrics
2. **enhanced-qwen-consumer** - Uses historical context for better predictions
3. **xgboost-trainer** - Trains models on historical data from ClickHouse

---

## ✅ Prerequisites

### System Requirements

- **CPU**: 4+ cores recommended
- **RAM**: 8GB minimum, 16GB+ recommended
- **Disk**: 50GB+ free space (ClickHouse needs storage)
- **Docker**: 20.10+ with Docker Compose v2

### Environment Variables

Create `.env` file:

```bash
# Kafka
KAFKA_BROKER=kafka:9093

# ClickHouse
CLICKHOUSE_HOST=clickhouse
CLICKHOUSE_PORT=9000
CLICKHOUSE_DB=sentinellm
CLICKHOUSE_PASSWORD=sentinel_admin_2025

# RAG Configuration
USE_RAG=true
MAX_CONTEXT_EXAMPLES=5
CONTEXT_MIN_CONFIDENCE=0.8
CONTEXT_LOOKBACK_DAYS=7

# Training
TRAINING_MIN_CONFIDENCE=0.75
TRAINING_DAYS=30
MIN_SAMPLES_PER_CLASS=100

# VictoriaMetrics
VICTORIA_METRICS_URL=http://victoria-metrics:8428

# Grafana
GRAFANA_API_KEY=your_grafana_api_key
```

---

## 🚀 Quick Start

### Step 1: Initialize ClickHouse Schema

```bash
# Start only ClickHouse first
docker-compose --profile clickhouse up clickhouse -d

# Wait for ClickHouse to be ready (2-3 minutes)
docker-compose exec clickhouse clickhouse-client --query "SELECT 1"

# Load the schema
docker-compose exec clickhouse clickhouse-client --multiquery < clickhouse_schema_hybrid.sql
```

### Step 2: Start Core Services

```bash
# Start core infrastructure
docker-compose up -d zookeeper kafka victoria-metrics grafana

# Wait for services to be ready
sleep 30
```

### Step 3: Start Hybrid Architecture

```bash
# Start everything with hybrid profile
docker-compose --profile hybrid up -d

# This starts:
# - clickhouse
# - hybrid-log-consumer (dual-write)
# - enhanced-qwen-consumer (with RAG)
```

### Step 4: Start Log Production

```bash
# Start log producer
docker-compose up -d log-producer

# Or start AWS/Azure pollers
docker-compose --profile aws up -d aws-log-poller
```

### Step 5: Verify Everything is Working

```bash
# Check logs are flowing
docker-compose logs -f hybrid-log-consumer

# Check Qwen RAG is working
docker-compose logs -f enhanced-qwen-consumer | grep "RAG"

# Query ClickHouse
docker-compose exec clickhouse clickhouse-client --query \
  "SELECT count() FROM sentinellm.raw_logs"
```

---

## 🎯 Deployment Profiles

### Available Profiles

```bash
# Minimal (Kafka + VictoriaMetrics + Grafana only)
docker-compose up -d

# With ClickHouse
docker-compose --profile clickhouse up -d

# Hybrid Architecture (ClickHouse + RAG)
docker-compose --profile hybrid up -d

# With Qwen RAG only
docker-compose --profile qwen-rag up -d

# Everything (Full stack)
docker-compose --profile full up -d

# AWS Integration
docker-compose --profile aws --profile hybrid up -d

# Azure Integration
docker-compose --profile azure --profile hybrid up -d
```

### Profile Comparison

| Profile | ClickHouse | Dual-Write | Qwen RAG | ML Training | Best For |
|---------|-----------|-----------|----------|-------------|----------|
| `default` | ❌ | ❌ | ❌ | ❌ | Basic real-time |
| `clickhouse` | ✅ | ✅ | ❌ | ✅ | Historical analytics |
| `hybrid` | ✅ | ✅ | ✅ | ✅ | **Recommended** |
| `qwen-rag` | ✅ | ❌ | ✅ | ❌ | Better predictions |
| `full` | ✅ | ✅ | ✅ | ✅ | Production |

---

## ⚙️ Configuration

### ClickHouse Configuration

Edit `configs/clickhouse-config.xml`:

```xml
<!-- Memory limits -->
<max_memory_usage>8000000000</max_memory_usage>  <!-- 8GB -->

<!-- Storage -->
<path>/var/lib/clickhouse/</path>

<!-- Retention -->
<merge_tree>
    <max_parts_in_total>10000</max_parts_in_total>
</merge_tree>
```

### RAG Configuration

Adjust in `.env`:

```bash
# How many similar logs to fetch
MAX_CONTEXT_EXAMPLES=5

# Minimum confidence for context logs
CONTEXT_MIN_CONFIDENCE=0.8

# How far back to search (days)
CONTEXT_LOOKBACK_DAYS=7

# Similarity threshold (lower = more similar)
SIMILARITY_THRESHOLD=0.4
```

### Training Configuration

```bash
# Minimum confidence for training data
TRAINING_MIN_CONFIDENCE=0.75

# Training data time range (days)
TRAINING_DAYS=30

# Minimum samples per classification class
MIN_SAMPLES_PER_CLASS=100

# Test set size (0.0 to 1.0)
TEST_SIZE=0.2
```

---

## 🎓 Training Models

### Manual Training

```bash
# Run XGBoost training
docker-compose run --rm xgboost-trainer

# This will:
# 1. Fetch historical logs from ClickHouse
# 2. Balance dataset
# 3. Extract features
# 4. Train XGBoost model
# 5. Save to ./models/
```

### Scheduled Training (Cron)

Add to crontab:

```bash
# Train model daily at 2 AM
0 2 * * * cd /path/to/SentinelLLM/LLMlogs && docker-compose run --rm xgboost-trainer

# Train weekly on Sundays
0 2 * * 0 cd /path/to/SentinelLLM/LLMlogs && docker-compose run --rm xgboost-trainer
```

### Check Model Performance

```bash
# View training logs
docker-compose logs xgboost-trainer

# Query model metadata from ClickHouse
docker-compose exec clickhouse clickhouse-client --query \
  "SELECT * FROM sentinellm.ml_model_metadata ORDER BY trained_at DESC LIMIT 5"
```

---

## 📊 Monitoring & Analytics

### Grafana Dashboards

Access Grafana: http://localhost:3000

1. **Real-time Dashboard** (VictoriaMetrics)
   - Log volume
   - Classification rates
   - Error trends
   - Anomaly detection

2. **Historical Dashboard** (ClickHouse)
   - Long-term trends
   - Pattern analysis
   - Model performance
   - Training data stats

### ClickHouse Analytics

```bash
# Get daily error trend
docker-compose exec clickhouse clickhouse-client --query \
  "SELECT toDate(timestamp) AS day, count() AS errors 
   FROM sentinellm.classified_logs 
   WHERE classification = 'error' 
   AND timestamp >= now() - INTERVAL 7 DAY 
   GROUP BY day ORDER BY day"

# Find similar logs (for debugging)
docker-compose exec clickhouse clickhouse-client --query \
  "SELECT message, classification, confidence 
   FROM sentinellm.classified_logs 
   WHERE ngramDistance(message, 'ERROR: Database timeout') < 0.3 
   LIMIT 10"

# Check RAG effectiveness
docker-compose exec clickhouse clickhouse-client --query \
  "SELECT 
     model_version,
     avg(confidence) AS avg_conf,
     count() AS total 
   FROM sentinellm.classified_logs 
   WHERE timestamp >= now() - INTERVAL 1 DAY 
   GROUP BY model_version"
```

### Useful SQL Queries

See `clickhouse_analytics_queries.sql` for 100+ ready-to-use queries!

---

## 🔧 Troubleshooting

### ClickHouse Not Starting

```bash
# Check logs
docker-compose logs clickhouse

# Common issues:
# 1. Port conflict
sudo lsof -i :9000 :8123

# 2. Permission issues
sudo chown -R 101:101 ./clickhouse-data

# 3. Memory limits
# Edit docker-compose.yml, increase memory
```

### RAG Not Working

```bash
# Check if context injector is connected
docker-compose logs enhanced-qwen-consumer | grep "Connected to ClickHouse"

# Verify historical data exists
docker-compose exec clickhouse clickhouse-client --query \
  "SELECT count() FROM sentinellm.classified_logs WHERE confidence >= 0.8"

# If count is 0, you need more data first
# Run without RAG initially, then enable RAG after 1 day
```

### Dual-Write Failing

```bash
# Check hybrid consumer logs
docker-compose logs hybrid-log-consumer

# Verify both targets are healthy
curl http://localhost:8428/health  # VictoriaMetrics
docker-compose exec clickhouse clickhouse-client --query "SELECT 1"  # ClickHouse

# Check if batches are being written
docker-compose logs hybrid-log-consumer | grep "Wrote"
```

### Model Training Fails

```bash
# Check training logs
docker-compose logs xgboost-trainer

# Common issues:
# 1. Not enough data
# Solution: Wait for more logs to accumulate

# 2. Class imbalance
# Solution: Lower MIN_SAMPLES_PER_CLASS in .env

# 3. Memory issues
# Solution: Reduce TRAINING_DAYS or increase Docker memory
```

---

## 🔄 Migration Guide

### From Old Architecture to Hybrid

#### Step 1: Backup Existing Data

```bash
# Backup Grafana dashboards
curl -H "Authorization: Bearer ${GRAFANA_API_KEY}" \
  http://localhost:3000/api/search > grafana_backup.json

# Backup VictoriaMetrics (if needed)
# Export metrics or just rely on ClickHouse going forward
```

#### Step 2: Deploy ClickHouse

```bash
# Add ClickHouse without disrupting existing services
docker-compose --profile clickhouse up clickhouse -d

# Initialize schema
docker-compose exec clickhouse clickhouse-client --multiquery < clickhouse_schema_hybrid.sql
```

#### Step 3: Start Dual-Write

```bash
# Start hybrid consumer (writes to both systems)
docker-compose --profile hybrid up hybrid-log-consumer -d

# Old log-consumer can keep running (no conflict)
# Just disable it later after verifying hybrid works
```

#### Step 4: Enable RAG (Optional)

```bash
# Wait 24 hours for historical data to accumulate
sleep $((24*60*60))

# Enable RAG
docker-compose --profile hybrid up enhanced-qwen-consumer -d

# Monitor performance improvement
docker-compose logs -f enhanced-qwen-consumer | grep confidence
```

#### Step 5: Train First Model

```bash
# Wait 7 days for good training data
# Then run first training
docker-compose run --rm xgboost-trainer
```

#### Step 6: Cleanup Old Services (Optional)

```bash
# Stop old log-consumer if hybrid works well
docker-compose stop log-consumer

# Remove from docker-compose.yml if satisfied
```

---

## 📈 Performance Benchmarks

### Expected Performance

| Metric | Value | Notes |
|--------|-------|-------|
| Ingestion Rate | 10,000 logs/sec | ClickHouse write |
| Query Latency | < 100ms | Simple aggregations |
| RAG Context Fetch | < 50ms | 5 similar logs |
| Dual-Write Overhead | ~5% | Minimal impact |
| Storage Compression | 10-20x | ClickHouse columnar |
| Model Training Time | 5-30 min | Depends on data size |

### Tuning Tips

1. **Increase ClickHouse batch size** for higher throughput:
   ```bash
   CLICKHOUSE_BATCH_SIZE=5000
   ```

2. **Adjust RAG lookback** to balance accuracy vs speed:
   ```bash
   CONTEXT_LOOKBACK_DAYS=3  # Faster queries
   ```

3. **Use materialized views** for common queries (already in schema)

4. **Partition pruning** - queries with timestamp filters are much faster

---

## 📚 Additional Resources

- **ClickHouse Documentation**: https://clickhouse.com/docs
- **VictoriaMetrics Guide**: https://docs.victoriametrics.com/
- **Qwen Model Info**: https://huggingface.co/Qwen
- **XGBoost Training**: https://xgboost.readthedocs.io/

---

## 🎯 Best Practices

### 1. Start Simple, Scale Up
- Begin with `--profile hybrid`
- Add AWS/Azure integration later
- Enable RAG after 24 hours of data

### 2. Monitor First, Optimize Later
- Use Grafana dashboards first
- Identify slow queries in ClickHouse
- Optimize based on actual usage

### 3. Regular Model Training
- Train weekly for production
- Compare model versions
- Roll back if accuracy drops

### 4. Data Retention
- Adjust TTL in schema based on disk space
- Archive old data if needed
- Keep training data longer

---

## ✅ Success Checklist

After deployment, verify:

- [ ] ClickHouse is receiving logs
- [ ] VictoriaMetrics is receiving metrics
- [ ] Grafana shows both data sources
- [ ] RAG context injection works
- [ ] Dual-write has no errors
- [ ] Model training completes successfully
- [ ] Analytics queries return data
- [ ] No memory/disk issues

---

## 🆘 Getting Help

**Issue tracker**: Check `TROUBLESHOOTING.md`
**Logs location**: `docker-compose logs [service-name]`
**ClickHouse queries**: See `clickhouse_analytics_queries.sql`
**Community**: GitHub Issues or project Discord

---

**Congratulations!** 🎉 You now have a production-ready hybrid log analysis system with:
- Real-time monitoring (VictoriaMetrics)
- Historical analytics (ClickHouse)
- AI-powered classification with context (Qwen + RAG)
- Continuous model improvement (XGBoost training)
