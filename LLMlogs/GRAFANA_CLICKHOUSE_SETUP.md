# 🎯 Grafana + ClickHouse Setup Guide

## ✅ Step 1: ClickHouse Plugin Installed
The ClickHouse plugin has been installed and Grafana restarted.

## 📊 Step 2: Add ClickHouse Data Source

1. **Open Grafana**: http://localhost:3000
2. **Login**: admin / admin (change if prompted)
3. **Navigate**: Configuration → Data Sources → Add data source
4. **Search for**: "ClickHouse" (should now appear!)
5. **Configure**:
   ```
   Name: ClickHouse SentinelLLM
   
   HTTP:
   - URL: http://clickhouse:8123
   - Access: Server (default)
   
   Auth:
   - Basic auth: ☑️ Enabled
   - User: default
   - Password: sentinel_admin_2025
   
   ClickHouse Settings:
   - Default Database: sentinellm
   - Protocol: Native (9000)
   - Server Address: clickhouse
   - Server Port: 9000
   ```

6. **Test & Save**: Click "Save & test" - should see "✅ Data source is working"

## 📈 Step 3: Import Dashboard

### Option A: Import JSON File
1. Go to: Dashboards → Import
2. Click: "Upload JSON file"
3. Select: `grafana-clickhouse-logs-dashboard.json`
4. Choose datasource: "ClickHouse SentinelLLM"
5. Click: Import

### Option B: Create Panels Manually
Use these SQL queries in Grafana panels:

#### 🔍 Query 1: Recent Logs Table
```sql
SELECT 
  timestamp,
  level,
  message,
  service,
  source_type,
  resource_id
FROM sentinellm.raw_logs
WHERE timestamp >= toDateTime($__from / 1000)
  AND timestamp <= toDateTime($__to / 1000)
ORDER BY timestamp DESC
LIMIT 100
```

#### 📊 Query 2: Total Log Count
```sql
SELECT count() as count 
FROM sentinellm.raw_logs 
WHERE timestamp >= toDateTime($__from / 1000) 
  AND timestamp <= toDateTime($__to / 1000)
```

#### 🥧 Query 3: Logs by Level (Pie Chart)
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

#### 📊 Query 4: Logs by Service (Bar Gauge)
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

#### 📈 Query 5: Log Rate Timeline (Time Series)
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

#### 🚨 Query 6: Error Logs Only
```sql
SELECT 
  timestamp,
  service,
  message,
  resource_id
FROM sentinellm.raw_logs
WHERE level = 'ERROR'
  AND timestamp >= toDateTime($__from / 1000)
  AND timestamp <= toDateTime($__to / 1000)
ORDER BY timestamp DESC
LIMIT 50
```

#### ☁️ Query 7: Logs by Cloud Provider
```sql
SELECT 
  source_type, 
  count() as count 
FROM sentinellm.raw_logs 
WHERE timestamp >= toDateTime($__from / 1000) 
  AND timestamp <= toDateTime($__to / 1000) 
GROUP BY source_type 
ORDER BY count DESC
```

## 🎨 Panel Configuration Tips

### For Table Panels:
- **Visualization**: Table
- **Format**: Table
- **Transform**: None needed
- **Time range**: Use $__from and $__to variables

### For Stat Panels (Count):
- **Visualization**: Stat
- **Format**: Table
- **Value**: Use the count column
- **Color mode**: Thresholds

### For Pie Charts:
- **Visualization**: Pie chart
- **Format**: Table
- **Labels field**: First column (level/service/source_type)
- **Values field**: count

### For Time Series:
- **Visualization**: Time series
- **Format**: Time series
- **X-axis**: time column
- **Y-axis**: count column

## 🔄 Dashboard Settings

### Recommended Settings:
- **Time range**: Last 6 hours
- **Refresh**: 30s auto-refresh
- **Timezone**: Browser time

### Variables (Optional):
Create these for filtering:
- `$service`: `SELECT DISTINCT service FROM sentinellm.raw_logs`
- `$level`: `SELECT DISTINCT level FROM sentinellm.raw_logs`
- `$source_type`: `SELECT DISTINCT source_type FROM sentinellm.raw_logs`

## 🧪 Testing the Setup

### 1. Check Data in ClickHouse:
```bash
docker exec sentinel-clickhouse clickhouse-client --user=default --password='sentinel_admin_2025' --query "SELECT count() FROM sentinellm.raw_logs"
```

### 2. Check Recent Logs:
```bash
docker exec sentinel-clickhouse clickhouse-client --user=default --password='sentinel_admin_2025' --query "SELECT timestamp, level, message FROM sentinellm.raw_logs ORDER BY timestamp DESC LIMIT 5 FORMAT Pretty"
```

### 3. Monitor New Logs Coming In:
```bash
watch -n 5 "docker exec sentinel-clickhouse clickhouse-client --user=default --password='sentinel_admin_2025' --query 'SELECT count() FROM sentinellm.raw_logs'"
```

## 🎯 What You Should See

After setup, your Grafana dashboard should display:

1. ✅ **Recent Logs Table**: Real-time table of latest 100 logs
2. ✅ **Total Count**: Number showing total logs in time range
3. ✅ **Pie Charts**: Distribution by level and cloud provider
4. ✅ **Bar Gauge**: Logs per service
5. ✅ **Time Series**: Log rate over time
6. ✅ **Error Table**: Filtered view of ERROR logs only

## 🔧 Troubleshooting

### "No data" in panels:
1. Check time range (last 6 hours should show data)
2. Verify ClickHouse connection in Data Sources
3. Run query manually in ClickHouse Web UI: http://localhost:8123/play
4. Check logs: `docker compose logs hybrid-log-consumer --tail=50`

### ClickHouse plugin not appearing:
1. Verify installation: `docker exec llmlogs-grafana-1 ls /var/lib/grafana/plugins/`
2. Restart Grafana: `docker restart llmlogs-grafana-1`
3. Check Grafana logs: `docker logs llmlogs-grafana-1 --tail=50`

### Authentication errors:
- Username: `default`
- Password: `sentinel_admin_2025`
- Database: `sentinellm`

## 📚 Next Steps

1. ✅ Add ClickHouse data source
2. ✅ Import dashboard or create panels
3. ✅ Set auto-refresh to 30s
4. ✅ Create alerts for ERROR logs spike
5. ✅ Add more analytics queries from CLICKHOUSE_WEB_GUIDE.md

## 🚀 Quick Start Commands

```bash
# Verify data is flowing
docker exec sentinel-clickhouse clickhouse-client --user=default --password='sentinel_admin_2025' --query "SELECT count() FROM sentinellm.raw_logs"

# Watch log count grow
watch -n 5 "docker exec sentinel-clickhouse clickhouse-client --user=default --password='sentinel_admin_2025' --query 'SELECT count() FROM sentinellm.raw_logs'"

# Check Grafana is running
docker ps | grep grafana

# Open Grafana
echo "Grafana: http://localhost:3000"
echo "ClickHouse Web UI: http://localhost:8123/play?user=default&password=sentinel_admin_2025"
```

---

**Need help?** Check `CLICKHOUSE_WEB_GUIDE.md` for 100+ example queries!
