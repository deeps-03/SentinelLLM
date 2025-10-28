# SentinelLLM Recommended Architecture

## Current State ✅
```
Log Producer → Kafka → Hybrid Consumer → ┬→ ClickHouse (logs)
                                          └→ VictoriaMetrics (metrics)
```

## Recommended Enhancement: Add Traces 🚀

```
┌─────────────────┐
│  Applications   │
│  (Instrumented) │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Kafka Topics   │
│  - logs         │
│  - metrics      │
│  - traces  ← NEW│
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Hybrid Consumer │
│  (Enhanced)     │
└────┬────┬───────┘
     │    │
     │    └──────────────────┐
     │                       │
     ▼                       ▼
┌──────────────┐    ┌────────────────┐
│  ClickHouse  │    │ VictoriaMetrics│
│              │    │                │
│ • Logs       │    │ • Real-time    │
│ • Traces ← NEW│   │   Metrics      │
│ • Analytics  │    │ • Dashboards   │
└──────┬───────┘    └────────┬───────┘
       │                     │
       └──────────┬──────────┘
                  │
                  ▼
           ┌──────────────┐
           │   Grafana    │
           │              │
           │ • Logs       │
           │ • Metrics    │
           │ • Traces     │
           │ • Correlate! │
           └──────────────┘
```

## Why This Architecture?

### ✅ Advantages

1. **Kafka is Your Buffer**
   - Handles 1000s of logs/sec easily
   - Built-in partitioning and scaling
   - No need for Loki pre-buffering

2. **ClickHouse for Logs + Traces**
   - Columnar storage = fast queries
   - SQL = complex analytics
   - Compression = cost-effective
   - Can correlate logs + traces in single query!

3. **VictoriaMetrics for Metrics**
   - Purpose-built for time-series
   - Lighter than ClickHouse for metrics
   - Better compression for metrics
   - Faster for real-time dashboards

4. **Best of Both Worlds**
   - ClickHouse: Heavy lifting (logs, traces, analytics)
   - VictoriaMetrics: Lightweight (real-time metrics)

### ⚠️ When to Simplify

**Use ClickHouse-only if:**
- Team is small (1-2 people)
- You want fewer moving parts
- Cost of extra database > benefit

**In that case:**
```
Everything → Kafka → Consumer → ClickHouse → Grafana
```

## Implementation Steps

### Step 1: Add Traces Schema to ClickHouse

```sql
-- Create traces table
CREATE TABLE sentinellm.traces (
    trace_id String,
    span_id String,
    parent_span_id Nullable(String),
    operation_name String,
    service_name String,
    start_time DateTime64(9),
    end_time DateTime64(9),
    duration_ns UInt64,
    status_code String,
    tags Map(String, String),
    events Array(Tuple(timestamp DateTime64(9), name String, attributes String)),
    resource_attributes Map(String, String),
    ingested_at DateTime DEFAULT now()
) ENGINE = MergeTree()
ORDER BY (service_name, start_time, trace_id)
PARTITION BY toYYYYMM(start_time)
TTL start_time + INTERVAL 90 DAY
SETTINGS index_granularity = 8192;

-- Index for fast trace lookups
ALTER TABLE sentinellm.traces 
ADD INDEX idx_trace_id trace_id TYPE bloom_filter GRANULARITY 1;

-- Create span relationships table (for trace visualization)
CREATE TABLE sentinellm.trace_spans (
    trace_id String,
    span_id String,
    parent_span_id String,
    depth UInt8,
    path Array(String)
) ENGINE = MergeTree()
ORDER BY (trace_id, depth, span_id);
```

### Step 2: Update Hybrid Consumer

Add trace processing method:

```python
def process_trace(self, trace_data):
    """Process and store trace data"""
    try:
        # Extract trace fields
        trace_id = trace_data.get('trace_id')
        span_id = trace_data.get('span_id')
        parent_span_id = trace_data.get('parent_span_id')
        
        # Calculate duration
        start_time = datetime.fromtimestamp(trace_data.get('start_time'))
        end_time = datetime.fromtimestamp(trace_data.get('end_time'))
        duration_ns = int((end_time - start_time).total_seconds() * 1e9)
        
        # Insert to ClickHouse
        self.clickhouse_client.execute("""
            INSERT INTO sentinellm.traces 
            (trace_id, span_id, parent_span_id, operation_name, service_name,
             start_time, end_time, duration_ns, status_code, tags, resource_attributes)
            VALUES
        """, [{
            'trace_id': trace_id,
            'span_id': span_id,
            'parent_span_id': parent_span_id,
            'operation_name': trace_data.get('operation_name'),
            'service_name': trace_data.get('service_name'),
            'start_time': start_time,
            'end_time': end_time,
            'duration_ns': duration_ns,
            'status_code': trace_data.get('status_code', 'UNSET'),
            'tags': trace_data.get('tags', {}),
            'resource_attributes': trace_data.get('resource_attributes', {})
        }])
        
    except Exception as e:
        logger.error(f"❌ Error processing trace: {e}")
```

### Step 3: Create Trace Producer (Optional)

```python
# trace_producer.py
import time
import random
from kafka import KafkaProducer
import json
from datetime import datetime
import uuid

producer = KafkaProducer(
    bootstrap_servers=['localhost:9092'],
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)

services = ['api-gateway', 'auth-service', 'payment-service', 'db-service']
operations = ['GET /api/users', 'POST /api/login', 'GET /api/products', 'DB Query']

def generate_trace():
    trace_id = str(uuid.uuid4())
    spans = []
    
    # Root span
    root_start = time.time()
    root_span = {
        'trace_id': trace_id,
        'span_id': str(uuid.uuid4()),
        'parent_span_id': None,
        'operation_name': 'HTTP Request',
        'service_name': 'api-gateway',
        'start_time': root_start,
        'end_time': root_start + random.uniform(0.1, 0.5),
        'status_code': 'OK',
        'tags': {'http.method': 'GET', 'http.url': '/api/users'}
    }
    spans.append(root_span)
    
    # Child spans
    for i in range(random.randint(2, 5)):
        child_start = root_start + random.uniform(0.01, 0.1)
        spans.append({
            'trace_id': trace_id,
            'span_id': str(uuid.uuid4()),
            'parent_span_id': root_span['span_id'],
            'operation_name': random.choice(operations),
            'service_name': random.choice(services),
            'start_time': child_start,
            'end_time': child_start + random.uniform(0.05, 0.2),
            'status_code': random.choice(['OK', 'OK', 'OK', 'ERROR']),
            'tags': {}
        })
    
    return spans

while True:
    trace_spans = generate_trace()
    for span in trace_spans:
        producer.send('traces', value=span)
    print(f"✅ Sent trace with {len(trace_spans)} spans")
    time.sleep(10)
```

### Step 4: Grafana Trace Visualization

**Useful ClickHouse Queries:**

```sql
-- Top slowest operations
SELECT 
    service_name,
    operation_name,
    avg(duration_ns / 1e6) as avg_duration_ms,
    count() as count
FROM sentinellm.traces
WHERE start_time > now() - INTERVAL 1 HOUR
GROUP BY service_name, operation_name
ORDER BY avg_duration_ms DESC
LIMIT 10;

-- Error rate by service
SELECT 
    service_name,
    countIf(status_code = 'ERROR') / count() * 100 as error_rate_percent
FROM sentinellm.traces
WHERE start_time > now() - INTERVAL 1 HOUR
GROUP BY service_name
ORDER BY error_rate_percent DESC;

-- Trace timeline (for Gantt chart)
SELECT 
    trace_id,
    span_id,
    parent_span_id,
    service_name,
    operation_name,
    start_time,
    duration_ns / 1e6 as duration_ms
FROM sentinellm.traces
WHERE trace_id = '<TRACE_ID>'
ORDER BY start_time;

-- Correlate logs with traces
SELECT 
    l.timestamp,
    l.service,
    l.level,
    l.message,
    t.operation_name,
    t.duration_ns / 1e6 as duration_ms
FROM sentinellm.raw_logs l
LEFT JOIN sentinellm.traces t 
    ON l.service = t.service_name 
    AND l.timestamp BETWEEN t.start_time AND t.end_time
WHERE l.timestamp > now() - INTERVAL 1 HOUR
    AND t.status_code = 'ERROR'
ORDER BY l.timestamp DESC;
```

## Comparison: Why Not Full Loki/Tempo/Prometheus Stack?

### Grafana Stack (Complex)
```
Logs → Loki → Grafana
Metrics → Prometheus → Grafana
Traces → Tempo → Grafana
```
**Cons:**
- 3 different databases to manage
- 3 different query languages (LogQL, PromQL, TraceQL)
- More complex deployment

### SentinelLLM Stack (Simpler)
```
Logs → ClickHouse → Grafana
Metrics → VictoriaMetrics → Grafana
Traces → ClickHouse → Grafana
```
**Pros:**
- 2 databases instead of 3
- SQL for logs + traces (easier)
- ClickHouse can correlate logs + traces
- VictoriaMetrics is Prometheus-compatible

## Cost Analysis

### Current Setup (Small Scale)
- **ClickHouse**: 100GB logs → ~10GB compressed
- **VictoriaMetrics**: 50GB metrics → ~5GB compressed
- **Kafka**: ~20GB temporary buffer
- **Total**: ~35GB storage

### With Traces Added
- **ClickHouse**: 100GB logs + 50GB traces → ~15GB compressed
- **VictoriaMetrics**: 50GB metrics → ~5GB compressed
- **Total**: ~20GB storage

**Savings**: ClickHouse compression is so good, traces add minimal cost!

## When to Scale

### Current Setup Limits
- **Logs**: ~10,000 logs/sec
- **Metrics**: ~100,000 metrics/sec (VictoriaMetrics)
- **Traces**: ~5,000 spans/sec

### If You Need More:
1. **Add Kafka partitions** (scale to 100k logs/sec)
2. **Add ClickHouse replicas** (read scaling)
3. **Shard ClickHouse** (write scaling)
4. **Use ClickHouse Keeper** (high availability)

## Summary

✅ **Keep Kafka** - it's your buffer, handles 1000s logs/sec easily
✅ **Keep ClickHouse** - logs + traces + analytics
✅ **Keep VictoriaMetrics** - real-time metrics
✅ **Add Traces to ClickHouse** - correlate logs + traces
❌ **No need for Loki** - ClickHouse is better for your use case

**Next Steps:**
1. Add traces schema to ClickHouse (provided above)
2. Update hybrid consumer to handle traces topic
3. (Optional) Create trace producer for demo
4. Create Grafana trace dashboards
5. Demo correlated logs + traces queries!
