# 🖱️ ClickHouse Web Interface Guide

## 📍 Accessing ClickHouse Web UI

You've already opened: **http://localhost:8123**

This is ClickHouse's web interface for running SQL queries and exploring data.

---

## 🎯 Getting Started with ClickHouse UI

### Step 1: Run Your First Query

Click on the **"Web SQL UI"** or **"Dashboard"** link.

In the query box, paste this:

```sql
-- Check if database exists
SHOW DATABASES;
```

Click **"Run"** or press **Ctrl+Enter**

You should see:
- `default`
- `sentinellm` ← **Your database!**
- `system`

---

### Step 2: Explore Your Data

```sql
-- View all tables in your database
SHOW TABLES FROM sentinellm;
```

You should see:
- `raw_logs` - All incoming logs
- `classified_logs` - AI-classified logs
- `anomalies` - Detected anomalies
- `model_training_data` - Data for ML training
- `ml_model_metadata` - Model training history
- `metrics_historical` - Historical metrics

---

### Step 3: Query Recent Logs

```sql
-- See the last 10 logs
SELECT 
    timestamp,
    message,
    level,
    source
FROM sentinellm.raw_logs
ORDER BY timestamp DESC
LIMIT 10;
```

---

### Step 4: Check Log Statistics

```sql
-- Count logs by level
SELECT 
    level,
    count() as total_logs
FROM sentinellm.raw_logs
GROUP BY level
ORDER BY total_logs DESC;
```

---

### Step 5: View Classified Logs (After Qwen starts)

```sql
-- See AI classifications
SELECT 
    timestamp,
    message,
    classification,
    confidence
FROM sentinellm.classified_logs
ORDER BY timestamp DESC
LIMIT 10;
```

---

## 🚀 Useful Queries to Try

### 1. **Error Analysis**
```sql
-- Find all errors from last hour
SELECT 
    timestamp,
    message,
    source
FROM sentinellm.raw_logs
WHERE level = 'ERROR'
  AND timestamp >= now() - INTERVAL 1 HOUR
ORDER BY timestamp DESC;
```

### 2. **Log Volume Over Time**
```sql
-- Logs per minute for last hour
SELECT 
    toStartOfMinute(timestamp) as minute,
    count() as log_count
FROM sentinellm.raw_logs
WHERE timestamp >= now() - INTERVAL 1 HOUR
GROUP BY minute
ORDER BY minute DESC;
```

### 3. **Top Log Sources**
```sql
-- Which services produce most logs?
SELECT 
    source,
    count() as total_logs
FROM sentinellm.raw_logs
GROUP BY source
ORDER BY total_logs DESC
LIMIT 10;
```

### 4. **Classification Accuracy (After 24 hours)**
```sql
-- Check AI confidence levels
SELECT 
    classification,
    avg(confidence) as avg_confidence,
    count() as total
FROM sentinellm.classified_logs
GROUP BY classification
ORDER BY total DESC;
```

### 5. **Anomaly Detection Results**
```sql
-- View detected anomalies
SELECT 
    timestamp,
    log_id,
    anomaly_score,
    reason
FROM sentinellm.anomalies
ORDER BY anomaly_score DESC
LIMIT 20;
```

---

## 📊 Advanced Analytics Queries

### Error Trends (7 Days)
```sql
SELECT 
    toDate(timestamp) as day,
    count() as error_count
FROM sentinellm.classified_logs
WHERE classification = 'error'
  AND timestamp >= now() - INTERVAL 7 DAY
GROUP BY day
ORDER BY day;
```

### Peak Hours Analysis
```sql
SELECT 
    toHour(timestamp) as hour_of_day,
    avg(c) as avg_logs_per_hour
FROM (
    SELECT 
        toStartOfHour(timestamp) as hour,
        count() as c
    FROM sentinellm.raw_logs
    WHERE timestamp >= now() - INTERVAL 7 DAY
    GROUP BY hour
)
GROUP BY hour_of_day
ORDER BY hour_of_day;
```

### Similar Log Search (RAG Feature)
```sql
-- Find logs similar to a specific error
SELECT 
    message,
    classification,
    confidence,
    ngramDistance(message, 'ERROR: Connection timeout') as similarity
FROM sentinellm.classified_logs
WHERE ngramDistance(message, 'ERROR: Connection timeout') < 0.4
ORDER BY similarity ASC
LIMIT 10;
```

---

## 🎨 Visualizations in ClickHouse UI

The ClickHouse web UI supports charts! After running a query:

1. Click **"Chart"** tab
2. Choose chart type:
   - **Line Chart** - For time series
   - **Bar Chart** - For comparisons
   - **Pie Chart** - For distributions

### Example: Log Volume Chart
```sql
SELECT 
    toStartOfHour(timestamp) as hour,
    count() as logs
FROM sentinellm.raw_logs
WHERE timestamp >= now() - INTERVAL 24 HOUR
GROUP BY hour
ORDER BY hour;
```

Then click **"Chart" → "Line"** to visualize!

---

## 💡 Pro Tips

### 1. **Save Queries**
Click **"Save"** to bookmark frequently used queries

### 2. **Format Query**
Use **Ctrl+Shift+F** to auto-format SQL

### 3. **Query History**
Click **"History"** to see past queries

### 4. **Export Results**
After running a query:
- Click **"Download"** → Choose format (CSV, JSON, Excel)

### 5. **Fast Queries**
Always add date filters for better performance:
```sql
WHERE timestamp >= now() - INTERVAL 1 DAY
```

---

## 🔍 Monitoring Your System

### Check if Data is Flowing
```sql
-- Run every minute to see if new logs arrive
SELECT 
    max(timestamp) as latest_log,
    count() as total_logs
FROM sentinellm.raw_logs;
```

If `latest_log` keeps updating → ✅ System is working!

### Database Size
```sql
-- Check storage usage
SELECT 
    table,
    formatReadableSize(sum(bytes)) as size,
    sum(rows) as rows
FROM system.parts
WHERE database = 'sentinellm'
  AND active
GROUP BY table
ORDER BY sum(bytes) DESC;
```

---

## 🎯 What to Look For

### When Everything is Working:
1. **raw_logs table** grows every second
2. **classified_logs table** gets AI predictions
3. **anomalies table** shows unusual patterns
4. **Queries return in < 100ms** (ClickHouse is FAST!)

### Troubleshooting:
```sql
-- If no data, check when last log arrived
SELECT max(timestamp) FROM sentinellm.raw_logs;

-- If it says "Unknown table", reinitialize schema:
-- Run in terminal: docker compose exec -T clickhouse clickhouse-client --multiquery < clickhouse_schema_hybrid.sql
```

---

## 📚 More Resources

- **100+ Pre-written Queries**: See `clickhouse_analytics_queries.sql` in your project
- **ClickHouse Docs**: https://clickhouse.com/docs
- **SQL Reference**: Click "Documentation" in the web UI

---

## 🎉 Quick Win: Run This Dashboard Query

```sql
-- Executive Dashboard
SELECT 
    'Total Logs' as metric,
    formatReadableQuantity(count()) as value
FROM sentinellm.raw_logs

UNION ALL

SELECT 
    'Logs Today' as metric,
    formatReadableQuantity(count()) as value
FROM sentinellm.raw_logs
WHERE timestamp >= today()

UNION ALL

SELECT 
    'Errors (Last Hour)' as metric,
    toString(count()) as value
FROM sentinellm.raw_logs
WHERE level = 'ERROR'
  AND timestamp >= now() - INTERVAL 1 HOUR

UNION ALL

SELECT 
    'Latest Log' as metric,
    toString(max(timestamp)) as value
FROM sentinellm.raw_logs;
```

This gives you an instant overview! 📊

---

**Happy Querying! 🚀**
