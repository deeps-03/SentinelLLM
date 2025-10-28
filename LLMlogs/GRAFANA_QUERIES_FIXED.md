# 🎯 CORRECT Grafana Queries for ClickHouse

## ✅ Available Columns in `sentinellm.raw_logs`:
- `timestamp` (DateTime64)
- `log_id` (String)
- `message` (String)
- `source` (String) - **NOT source_type**
- `level` (String)
- `service` (String)
- `host` (String)
- `environment` (String)
- `labels` (Map)
- `raw_data` (String)
- `ingested_at` (DateTime)

---

## 📋 Query 1: Recent Logs Table
**Panel Type**: Table
**Visualization**: Table

```sql
SELECT 
  timestamp,
  level,
  service,
  message,
  source,
  host
FROM sentinellm.raw_logs
WHERE timestamp >= toDateTime($__from / 1000)
  AND timestamp <= toDateTime($__to / 1000)
ORDER BY timestamp DESC
LIMIT 100
```

---

## 📊 Query 2: Total Log Count
**Panel Type**: Stat
**Visualization**: Stat

```sql
SELECT count() as count 
FROM sentinellm.raw_logs 
WHERE timestamp >= toDateTime($__from / 1000) 
  AND timestamp <= toDateTime($__to / 1000)
```

---

## 🥧 Query 3: Logs by Level (Pie Chart)
**Panel Type**: Pie chart
**Visualization**: Pie chart

```sql
SELECT 
  level, 
  count() as count 
FROM sentinellm.raw_logs 
WHERE timestamp >= toDateTime($__from / 1000) 
  AND timestamp <= toDateTime($__to / 1000) 
GROUP BY level 
ORDER BY count DESC
```

---

## 📊 Query 4: Logs by Service (Bar Gauge)
**Panel Type**: Bar gauge
**Visualization**: Bar gauge

```sql
SELECT 
  service, 
  count() as count 
FROM sentinellm.raw_logs 
WHERE timestamp >= toDateTime($__from / 1000) 
  AND timestamp <= toDateTime($__to / 1000) 
GROUP BY service 
ORDER BY count DESC 
LIMIT 10
```

---

## 📈 Query 5: Log Rate Over Time (Time Series)
**Panel Type**: Time series
**Visualization**: Time series
**Format**: Time series

```sql
SELECT 
  toStartOfMinute(timestamp) as time,
  count() as count
FROM sentinellm.raw_logs
WHERE timestamp >= toDateTime($__from / 1000)
  AND timestamp <= toDateTime($__to / 1000)
GROUP BY time
ORDER BY time
```

---

## 🚨 Query 6: Error Logs Only
**Panel Type**: Table
**Visualization**: Table

```sql
SELECT 
  timestamp,
  service,
  message,
  host,
  source
FROM sentinellm.raw_logs
WHERE level = 'ERROR'
  AND timestamp >= toDateTime($__from / 1000)
  AND timestamp <= toDateTime($__to / 1000)
ORDER BY timestamp DESC
LIMIT 50
```

---

## ☁️ Query 7: Logs by Source (Cloud Provider)
**Panel Type**: Pie chart
**Visualization**: Pie chart

```sql
SELECT 
  source, 
  count() as count 
FROM sentinellm.raw_logs 
WHERE timestamp >= toDateTime($__from / 1000) 
  AND timestamp <= toDateTime($__to / 1000) 
GROUP BY source 
ORDER BY count DESC
```

---

## 🔍 Query 8: Logs by Environment
**Panel Type**: Bar gauge
**Visualization**: Bar gauge

```sql
SELECT 
  environment, 
  count() as count 
FROM sentinellm.raw_logs 
WHERE timestamp >= toDateTime($__from / 1000) 
  AND timestamp <= toDateTime($__to / 1000) 
GROUP BY environment 
ORDER BY count DESC
```

---

## 🎯 STEP-BY-STEP: Create Your First Panel

### 1. In Grafana Dashboard Editor:
- Click **"Add"** → **"Visualization"**
- Select data source: **"grafana-clickhouse-datasource"**

### 2. Configure Query:
- **Database**: `sentinellm`
- **Table**: `raw_logs` (NOT the .inner_id table!)
- **Query Type**: **SQL Editor** (not Table/Logs/Time Series buttons)
- **Format**: **Table** (for table panels) or **Time series** (for graphs)

### 3. Paste This Simple Query First:
```sql
SELECT 
  timestamp,
  level,
  message,
  service
FROM sentinellm.raw_logs
ORDER BY timestamp DESC
LIMIT 10
```

### 4. Click **"Run Query"** - You should see data!

### 5. Then Add Time Filter:
```sql
SELECT 
  timestamp,
  level,
  message,
  service
FROM sentinellm.raw_logs
WHERE timestamp >= toDateTime($__from / 1000)
  AND timestamp <= toDateTime($__to / 1000)
ORDER BY timestamp DESC
LIMIT 100
```

### 6. Change Visualization:
- For logs: **Table**
- For metrics: **Stat**, **Gauge**, **Bar gauge**
- For trends: **Time series**, **Graph**

---

## 🧪 Test Query in ClickHouse First:

Before using in Grafana, test in ClickHouse Web UI (http://localhost:8123/play):

```sql
-- Simple test
SELECT * FROM sentinellm.raw_logs LIMIT 5;

-- With time filter (last hour)
SELECT 
  timestamp,
  level,
  message,
  service
FROM sentinellm.raw_logs
WHERE timestamp >= now() - INTERVAL 1 HOUR
ORDER BY timestamp DESC
LIMIT 10;

-- Count by level
SELECT level, count() as count 
FROM sentinellm.raw_logs 
GROUP BY level;
```

---

## 🔧 Troubleshooting

### Error: "Unknown expression identifier 'source_type'"
❌ **Wrong**: Using `source_type` column
✅ **Correct**: Use `source` column

### Error: "No data"
1. Check time range (use "Last 6 hours" or "Last 24 hours")
2. Verify table name is `raw_logs` not `.inner_id...`
3. Make sure Format is correct:
   - **Table** panels → Format: **Table**
   - **Time series** panels → Format: **Time series**
4. Run query in ClickHouse Web UI first to verify data exists

### Wrong Table Selected
❌ **Don't use**: `.inner_id.5415862b-bacf-...`
✅ **Use**: `raw_logs`

---

## 🚀 Quick Start in Grafana

1. **Add Panel** → Select ClickHouse datasource
2. **Switch to SQL Editor mode**
3. **Paste this simple query**:
```sql
SELECT timestamp, level, message, service
FROM sentinellm.raw_logs
ORDER BY timestamp DESC
LIMIT 20
```
4. **Click "Run Query"**
5. **Change Visualization to "Table"**
6. **Save!**

You should see logs immediately! 🎉
