# 🚀 ClickHouse Integration - Quick Reference

## What is This?

ClickHouse integration adds **long-term log storage** and **advanced analytics** to SentinelLLM.

```
Before: Logs → Kafka → AI Classification → (disappears after a few days)
After:  Logs → Kafka → AI Classification → ClickHouse → (stored forever + analytics)
```

## 🎯 Benefits

| Feature | Before | After |
|---------|--------|-------|
| **Log Retention** | Days | Years |
| **Storage Cost** | High | 10-100x cheaper (compression) |
| **Analytics** | Limited | Full SQL analytics |
| **ML Training** | Small datasets | Millions of historical logs |
| **Query Speed** | N/A | Billions of rows in seconds |

## ⚡ Quick Start (3 Commands)

```bash
# 1. Start everything with ClickHouse
./start_clickhouse.sh

# 2. Wait 2 minutes, then verify
python verify_clickhouse.py

# 3. Run analytics
python clickhouse_analytics.py
```

## 📊 What You Can Do

### 1. **Real-Time Analytics**

```sql
-- Top error patterns this week
SELECT 
    substring(message, 1, 80) as error,
    count() as occurrences
FROM logs
WHERE classification = 'incident'
    AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY error
ORDER BY occurrences DESC
LIMIT 20;
```

### 2. **ML Model Training**

```python
from clickhouse_ml_pipeline import ClickHouseMLPipeline

pipeline = ClickHouseMLPipeline()
df = pipeline.fetch_training_data(days=90)
metrics = pipeline.train_xgboost_model(df)

# Output: New model trained on 500,000 historical logs!
```

### 3. **Service Health Monitoring**

```python
from clickhouse_analytics import ClickHouseAnalytics

analytics = ClickHouseAnalytics()
analytics.service_health_dashboard(hours=24)

# Output: Which services had the most incidents in last 24h
```

## 📁 Files Created

```
LLMlogs/
├── clickhouse_writer.py           # Writes Kafka logs to ClickHouse
├── clickhouse_ml_pipeline.py      # ML training on historical data
├── clickhouse_analytics.py        # Pre-built analytics queries
├── clickhouse_queries.sql         # 100+ SQL query examples
├── CLICKHOUSE_GUIDE.md            # Complete documentation
├── verify_clickhouse.py           # Verification script
├── start_clickhouse.sh            # Easy startup script
├── configs/
│   ├── clickhouse-config.xml      # ClickHouse server config
│   └── clickhouse-users.xml       # User permissions
├── Dockerfile.clickhouse_writer   # Docker build file
└── requirements_clickhouse.txt    # Python dependencies
```

## 🔍 How It Works

```
┌──────────────┐
│  Log Sources │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│    Loki      │ (Buffer)
└──────┬───────┘
       │
       ▼
┌──────────────┐
│    Kafka     │ (Stream)
└──────┬───────┘
       │
       ├─────────────────┐
       │                 │
       ▼                 ▼
┌──────────────┐  ┌──────────────┐
│ AI Classify  │  │   ClickHouse │
│   (Qwen)     │  │    Writer    │
└──────┬───────┘  └──────┬───────┘
       │                 │
       ▼                 ▼
┌──────────────┐  ┌──────────────┐
│ VictoriaMetr │  │  ClickHouse  │
│   (Metrics)  │  │   Database   │
└──────┬───────┘  └──────┬───────┘
       │                 │
       ▼                 ▼
┌──────────────┐  ┌──────────────┐
│   Grafana    │  │  Analytics   │
│  (Realtime)  │  │  (Historical)│
└──────────────┘  └──────────────┘
```

## 🎓 Usage Examples

### Check if Working

```bash
# Verify integration
python verify_clickhouse.py

# Check log count
docker exec sentinel-clickhouse clickhouse-client \
  --query "SELECT count() FROM sentinel_logs.logs"

# View recent logs
docker exec sentinel-clickhouse clickhouse-client \
  --database sentinel_logs \
  --query "SELECT * FROM logs ORDER BY timestamp DESC LIMIT 10"
```

### Run Analytics

```bash
# Python analytics
python clickhouse_analytics.py

# Interactive SQL
docker exec -it sentinel-clickhouse clickhouse-client \
  --database sentinel_logs
```

### Train ML Models

```bash
# Train new model on historical data
python clickhouse_ml_pipeline.py

# Models saved to: ./models_clickhouse/
# - xgboost_model_clickhouse.pkl
# - vectorizer_clickhouse.pkl
# - label_encoder_clickhouse.pkl
```

## 📈 Performance

| Operation | Performance |
|-----------|-------------|
| **Write Speed** | 100,000+ rows/sec |
| **Query Speed** | Scan 1 billion rows < 1 sec |
| **Compression** | 10-100x (LZ4) |
| **Storage** | 1 million logs ≈ 100-500 MB |

## 🛠️ Common Commands

```bash
# Start services
./start_clickhouse.sh

# Stop services
docker-compose --profile clickhouse down

# View writer logs
docker logs -f sentinel-clickhouse-writer

# Check database size
docker exec sentinel-clickhouse clickhouse-client \
  --query "SELECT formatReadableSize(sum(bytes_on_disk)) FROM system.parts \
           WHERE database = 'sentinel_logs' AND active"

# Backup data
docker exec sentinel-clickhouse clickhouse-client \
  --query "SELECT * FROM sentinel_logs.logs FORMAT CSVWithNames" \
  > backup.csv

# Optimize tables (merge small parts)
docker exec sentinel-clickhouse clickhouse-client \
  --query "OPTIMIZE TABLE sentinel_logs.logs FINAL"
```

## 🐛 Troubleshooting

### "Failed to connect to ClickHouse"

```bash
# Check if running
docker ps | grep clickhouse

# If not, start it
docker-compose --profile clickhouse up -d clickhouse

# Check logs
docker logs sentinel-clickhouse
```

### "No data in tables"

```bash
# Check writer service
docker logs sentinel-clickhouse-writer

# Should see:
# ✅ Connected to ClickHouse
# ✅ Wrote 1000 logs to ClickHouse

# If not running
docker-compose --profile clickhouse up -d clickhouse-writer
```

### "Query too slow"

```sql
-- Optimize tables
OPTIMIZE TABLE logs FINAL;
OPTIMIZE TABLE anomalies FINAL;

-- Check if too many parts
SELECT count() FROM system.parts 
WHERE database = 'sentinel_logs' AND active;

-- If > 100, tables need optimization
```

## 📚 Documentation

- **Complete Guide**: `CLICKHOUSE_GUIDE.md`
- **SQL Examples**: `clickhouse_queries.sql`
- **Python API**: Docstrings in `clickhouse_ml_pipeline.py`

## 🎉 What's Next?

1. ✅ **Generate Data**: Let system run for a few hours
2. ✅ **Explore Analytics**: Run `clickhouse_analytics.py`
3. ✅ **Train Models**: Execute `clickhouse_ml_pipeline.py`
4. ✅ **Build Dashboards**: Create Grafana visualizations
5. ✅ **Set Alerts**: Configure anomaly rules

## 💡 Tips

- **Wait for Data**: New installation needs 5-10 minutes to accumulate logs
- **Compression Works**: Storage will be 10-100x smaller than raw logs
- **Batch Inserts**: Writer automatically batches for efficiency
- **TTL Enabled**: Logs auto-delete after 1 year (configurable)
- **Partitioned**: Data partitioned by month for fast queries

## 🆘 Need Help?

1. Run verification: `python verify_clickhouse.py`
2. Check logs: `docker logs sentinel-clickhouse-writer`
3. Read guide: `cat CLICKHOUSE_GUIDE.md`
4. Try examples: `cat clickhouse_queries.sql`

---

**Status**: ✅ Production Ready | **License**: Same as SentinelLLM | **Support**: See CLICKHOUSE_GUIDE.md
