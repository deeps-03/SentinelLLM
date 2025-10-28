# ⚡ Quick Commands - SentinelLLM

## 🚀 Most Important Commands

### 1. Check Everything is Running
```bash
docker ps
```
All services should show "Up" status

---

### 2. Watch Logs Being Generated
```bash
docker compose logs -f --tail=20 log-producer
```
Press `Ctrl+C` to stop watching

---

### 3. ClickHouse - See Your Data

**Open in browser:** http://localhost:8123

**Click "Web SQL UI" and run these queries:**

```sql
-- How many logs?
SELECT count() FROM sentinellm.raw_logs;
```

```sql
-- Latest 10 logs
SELECT timestamp, level, message, service 
FROM sentinellm.raw_logs 
ORDER BY timestamp DESC 
LIMIT 10;
```

```sql
-- Errors by service
SELECT service, count() as errors
FROM sentinellm.raw_logs
WHERE level = 'ERROR'
GROUP BY service
ORDER BY errors DESC;
```

---

### 4. Grafana Dashboards

**Open in browser:** http://localhost:3000
- Username: `admin`
- Password: `admin`

Then import dashboards from:
- `grafana-dashboard.json`
- `grafana-clickhouse-dashboard.json`

---

### 5. Check Individual Services

```bash
# Hybrid consumer (dual-write)
docker compose logs -f hybrid-log-consumer

# AI classifier (Qwen)
docker compose logs -f enhanced-qwen-consumer

# Anomaly detector
docker compose logs -f anomaly-detector
```

---

### 6. Restart a Service

```bash
# Restart specific service
docker compose restart hybrid-log-consumer

# Restart everything
docker compose restart
```

---

### 7. Stop Everything

```bash
# Stop but keep data
docker compose down

# Stop and delete data (careful!)
docker compose down -v
```

---

### 8. Start Everything

```bash
cd /home/indresh/SentinelLLM/LLMlogs
./start_complete_pipeline.sh
```

---

## 🎯 Quick Troubleshooting

### No data in ClickHouse?
```bash
# Initialize database
docker compose exec -T clickhouse clickhouse-client --multiquery < clickhouse_schema_hybrid.sql

# Check if logs are arriving
docker compose logs -f log-producer
```

### Service not starting?
```bash
# Check status
docker compose ps

# View error logs
docker compose logs [service-name]

# Rebuild and restart
docker compose up -d --build [service-name]
```

### Qwen taking too long?
```bash
# Check build progress
docker compose logs enhanced-qwen-consumer

# This is normal - it compiles for 5-10 minutes on first run
```

---

## 📊 Presentation Demo Commands

### 1. Show it's working
```bash
docker ps
```

### 2. Watch logs flow
```bash
docker compose logs -f --tail=10 log-producer
```

### 3. Query in ClickHouse
Open http://localhost:8123 and run:
```sql
SELECT service, count() as total_logs
FROM sentinellm.raw_logs
GROUP BY service
ORDER BY total_logs DESC;
```

### 4. Show Grafana
Open http://localhost:3000 and show dashboards

---

## 💡 Pro Tips

- **Terminal setup:** Open 3 terminals side-by-side
  - Terminal 1: `docker ps` (status)
  - Terminal 2: `docker compose logs -f log-producer` (logs)
  - Terminal 3: Commands as needed

- **Browser setup:** Have 2 tabs ready
  - Tab 1: http://localhost:8123 (ClickHouse)
  - Tab 2: http://localhost:3000 (Grafana)

- **Before demo:** Run all services 10 minutes early to ensure everything is warmed up

---

## 🆘 Emergency Commands

### Everything is broken, start fresh:
```bash
# Warning: This deletes all data!
docker compose down -v
docker system prune -f
./start_complete_pipeline.sh
```

### Just restart the pipeline:
```bash
docker compose restart
```

### Check what's using resources:
```bash
docker stats
```

---

## ✅ Pre-Presentation Checklist

Run these 5 minutes before presenting:

```bash
# 1. Check all services
docker ps | wc -l  # Should show 8-10 containers

# 2. Verify log producer
docker compose logs --tail=5 log-producer

# 3. Test ClickHouse
docker compose exec clickhouse clickhouse-client --query "SELECT count() FROM sentinellm.raw_logs"

# 4. Open browsers
# - http://localhost:8123
# - http://localhost:3000

# 5. Close unnecessary apps
```

---

**You're ready! 🚀**
