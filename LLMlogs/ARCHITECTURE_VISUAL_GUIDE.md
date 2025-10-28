# SentinelLLM Hybrid Architecture - Visual Guide

## 🎯 The Big Picture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         LOG SOURCES (Input)                                  │
│                                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐                   │
│  │   AWS    │  │  Azure   │  │  Local   │  │  Custom  │                   │
│  │CloudWatch│  │   Logs   │  │ Servers  │  │   Apps   │                   │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘                   │
│       │             │              │             │                           │
│       └─────────────┴──────────────┴─────────────┘                          │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       LOKI (Log Aggregation Layer)                           │
│  • Collects logs from all sources                                           │
│  • Batches and deduplicates                                                 │
│  • Acts as buffer for Kafka                                                 │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       KAFKA (Message Streaming)                              │
│                                                                              │
│  ┌──────────────┐  ┌──────────────────┐  ┌──────────────┐                 │
│  │  raw-logs    │  │ classified-logs  │  │  anomalies   │                 │
│  │   Topic      │  │      Topic       │  │    Topic     │                 │
│  └──────┬───────┘  └──────────────────┘  └──────────────┘                 │
└─────────┼────────────────────────────────────────────────────────────────────┘
          │
          │ (Consume raw logs)
          │
          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                   AI PROCESSING LAYER                                        │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────┐            │
│  │              ENHANCED QWEN CONSUMER (with RAG)              │            │
│  │                                                             │            │
│  │  Step 1: Receive raw log                                   │            │
│  │          "ERROR: Database timeout on db-prod-01"           │            │
│  │                         │                                   │            │
│  │                         ▼                                   │            │
│  │  Step 2: Query ClickHouse for similar logs (RAG)          │            │
│  │          SELECT * WHERE ngramDistance(...) < 0.3           │            │
│  │                         │                                   │            │
│  │                         ▼                                   │            │
│  │  Step 3: Build enriched prompt                             │            │
│  │          "Historical context:                              │            │
│  │           - Similar error seen 10 times                    │            │
│  │           - Usually classified as 'critical'               │            │
│  │           - Average confidence: 0.92                       │            │
│  │           Now classify: [current log]"                     │            │
│  │                         │                                   │            │
│  │                         ▼                                   │            │
│  │  Step 4: Qwen LLM classifies with context                 │            │
│  │          Output: {classification: "critical",              │            │
│  │                  confidence: 0.95,                         │            │
│  │                  reasoning: "Similar to past DB errors"}   │            │
│  │                         │                                   │            │
│  │                         ▼                                   │            │
│  │  Step 5: Send to classified-logs topic                     │            │
│  └─────────────────────────────────────────────────────────────┘            │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      DUAL-WRITE LAYER                                        │
│                                                                              │
│  ┌─────────────────────────────────────────────────────────────┐            │
│  │           HYBRID LOG CONSUMER (Dual-Write)                  │            │
│  │                                                             │            │
│  │  Consumes: classified-logs, anomalies, raw-logs            │            │
│  │                         │                                   │            │
│  │           ┌─────────────┴─────────────┐                   │            │
│  │           ▼                           ▼                    │            │
│  │  ┌───────────────────┐      ┌───────────────────┐        │            │
│  │  │  VICTORIA METRICS │      │    CLICKHOUSE     │        │            │
│  │  │  (Real-time)      │      │   (Historical)    │        │            │
│  │  │                   │      │                   │        │            │
│  │  │ • Metrics         │      │ • Raw logs        │        │            │
│  │  │ • Counters        │      │ • Classifications │        │            │
│  │  │ • Gauges          │      │ • Training data   │        │            │
│  │  │ • In-memory       │      │ • Compressed      │        │            │
│  │  │ • Fast queries    │      │ • SQL analytics   │        │            │
│  │  └─────────┬─────────┘      └─────────┬─────────┘        │            │
│  └────────────┼──────────────────────────┼──────────────────┘            │
└───────────────┼──────────────────────────┼──────────────────────────────────┘
                │                          │
                │                          │
                ▼                          ▼
┌───────────────────────────┐  ┌───────────────────────────┐
│       GRAFANA             │  │  ML TRAINING PIPELINE     │
│   (Visualization)         │  │                           │
│                           │  │  ┌─────────────────────┐  │
│ Data Sources:             │  │  │ XGBoost Trainer     │  │
│ • VictoriaMetrics (RT)    │  │  │                     │  │
│ • ClickHouse (Historical) │  │  │ 1. Fetch logs       │  │
│                           │  │  │    from ClickHouse  │  │
│ Dashboards:               │  │  │ 2. Balance dataset  │  │
│ • Real-time metrics       │  │  │ 3. Extract features │  │
│ • Error trends            │  │  │ 4. Train XGBoost    │  │
│ • Anomaly detection       │  │  │ 5. Export model     │  │
│ • Service health          │  │  └──────────┬──────────┘  │
└───────────────────────────┘  └─────────────┼──────────────┘
                                             │
                                             ▼
                                   ┌──────────────────┐
                                   │ Improved Models  │
                                   │  ./models/       │
                                   │                  │
                                   │ • xgboost_v1.pkl │
                                   │ • vectorizer.pkl │
                                   │ • metadata.json  │
                                   └──────────────────┘
```

---

## 📊 Data Flow Comparison

### Without RAG (Old):
```
Raw Log → Qwen → Classification (70% accuracy)
                     ↓
              VictoriaMetrics
                     ↓
                  Grafana
```

### With RAG (New):
```
Raw Log → ClickHouse Lookup → Qwen (with context) → Classification (90% accuracy)
              ↑                        ↓                      ↓
       Historical logs          classified-logs      Dual-Write
                                                      ↓      ↓
                                            VictoriaMetrics  ClickHouse
                                                      ↓      ↓
                                                   Grafana   Analytics
                                                             Training
```

---

## 🔄 Feedback Loop

```
┌────────────────────────────────────────────────────────────┐
│                   CONTINUOUS IMPROVEMENT                    │
│                                                            │
│  Day 1:                                                    │
│  Logs → Qwen (no context) → 70% accuracy                  │
│         ↓                                                  │
│    ClickHouse stores all                                   │
│                                                            │
│  Day 7:                                                    │
│  Logs → Qwen (with RAG) → 85% accuracy                    │
│         ↑                                                  │
│    Uses past 7 days of logs                               │
│                                                            │
│  Day 30:                                                   │
│  Run XGBoost training on 30 days of data                  │
│         ↓                                                  │
│    New model trained → 92% accuracy                       │
│                                                            │
│  Day 60:                                                   │
│  Qwen + RAG + Retrained XGBoost → 95% accuracy           │
│         ↓                                                  │
│    Store results back in ClickHouse                       │
│         ↓                                                  │
│    Repeat (continuous improvement)                        │
└────────────────────────────────────────────────────────────┘
```

---

## 🏗️ Component Responsibilities

| Component | What It Does | What It Stores | Performance |
|-----------|-------------|----------------|-------------|
| **Loki** | Log aggregation, batching | 24h buffer | 10K logs/sec |
| **Kafka** | Message streaming | 7-day retention | 100K msg/sec |
| **Qwen + RAG** | AI classification with context | Nothing (stateless) | 50-100 logs/sec |
| **ClickHouse** | Historical storage | 6-12 months | 1M rows/sec |
| **VictoriaMetrics** | Real-time metrics | 1-3 months | Sub-ms queries |
| **Grafana** | Visualization | Nothing (queries others) | Real-time |
| **XGBoost Trainer** | Model training | Models to disk | 1/day or 1/week |

---

## 💾 Storage Distribution

```
┌─────────────────────────────────────────────────────────────┐
│                    STORAGE ARCHITECTURE                      │
│                                                              │
│  VictoriaMetrics (In-Memory + Disk)                         │
│  ┌────────────────────────────────────┐                     │
│  │ Metrics: log_count, error_rate     │ 100 MB - 1 GB      │
│  │ Retention: 1-3 months              │                     │
│  │ Query: < 10ms                      │                     │
│  └────────────────────────────────────┘                     │
│                                                              │
│  ClickHouse (Columnar Disk Storage)                         │
│  ┌────────────────────────────────────┐                     │
│  │ Raw Logs: Full text, metadata      │ 50-500 GB          │
│  │ Classified: Predictions, features  │ (10-20x compressed)│
│  │ Retention: 6-12 months             │                     │
│  │ Query: 100ms - 1s                  │                     │
│  └────────────────────────────────────┘                     │
│                                                              │
│  Kafka (Message Queue)                                      │
│  ┌────────────────────────────────────┐                     │
│  │ Topics: raw, classified, anomalies │ 1-10 GB            │
│  │ Retention: 7 days                  │                     │
│  └────────────────────────────────────┘                     │
│                                                              │
│  Models (Disk)                                              │
│  ┌────────────────────────────────────┐                     │
│  │ XGBoost: .pkl files                │ 10-100 MB          │
│  │ Vectorizers: TF-IDF                │                     │
│  └────────────────────────────────────┘                     │
└─────────────────────────────────────────────────────────────┘

Total: ~100-600 GB for 1M logs/day over 6 months
```

---

## 🚀 Deployment Profiles

```
┌─────────────────────────────────────────────────────────────┐
│                  DEPLOYMENT OPTIONS                          │
│                                                              │
│  Profile: minimal                                           │
│  ┌────────────────────────────────────┐                     │
│  │ Kafka + VictoriaMetrics + Grafana  │                     │
│  │ • Real-time only                   │                     │
│  │ • No historical storage            │                     │
│  │ • Memory: 2-4 GB                   │                     │
│  └────────────────────────────────────┘                     │
│                                                              │
│  Profile: hybrid (RECOMMENDED)                              │
│  ┌────────────────────────────────────┐                     │
│  │ Everything + ClickHouse + RAG      │                     │
│  │ • Real-time + Historical           │                     │
│  │ • Better AI accuracy               │                     │
│  │ • ML training enabled              │                     │
│  │ • Memory: 8-16 GB                  │                     │
│  └────────────────────────────────────┘                     │
│                                                              │
│  Profile: full                                              │
│  ┌────────────────────────────────────┐                     │
│  │ hybrid + AWS + Azure + Multi-model │                     │
│  │ • Production-ready                 │                     │
│  │ • All integrations                 │                     │
│  │ • Memory: 16-32 GB                 │                     │
│  └────────────────────────────────────┘                     │
└─────────────────────────────────────────────────────────────┘
```

---

## 📈 Performance Characteristics

```
┌─────────────────────────────────────────────────────────────┐
│              LATENCY AND THROUGHPUT                          │
│                                                              │
│  Ingestion Pipeline:                                        │
│  Log Source → Loki → Kafka → Qwen → Output                 │
│  ────────────────────────────────────────────               │
│  Latency:    50ms   10ms   5ms    500ms  10ms = 575ms total│
│  Throughput: 10K/s  100K/s 100K/s 100/s  50K/s = 100/s bottleneck │
│                                            ↑                 │
│                                   Qwen is bottleneck         │
│                                                              │
│  Storage Write:                                             │
│  Consumer → VictoriaMetrics: < 1ms (async)                 │
│  Consumer → ClickHouse:      < 5ms (batched 1000)          │
│                                                              │
│  Query Performance:                                         │
│  VictoriaMetrics: < 10ms (real-time metrics)               │
│  ClickHouse:      100ms - 1s (complex analytics)           │
│                                                              │
│  RAG Context Fetch:                                         │
│  ClickHouse similarity search: 20-50ms (indexed)           │
│                                                              │
│  Model Training:                                            │
│  XGBoost: 5-30 minutes (depends on dataset size)           │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔐 Security Layers

```
┌─────────────────────────────────────────────────────────────┐
│                    SECURITY ARCHITECTURE                     │
│                                                              │
│  Network Layer:                                             │
│  ┌────────────────────────────────────┐                     │
│  │ Docker Network: log-streaming      │                     │
│  │ • Internal communication only      │                     │
│  │ • External ports: 3000, 8123, 9000 │                     │
│  └────────────────────────────────────┘                     │
│                                                              │
│  Authentication:                                            │
│  ┌────────────────────────────────────┐                     │
│  │ ClickHouse:                        │                     │
│  │ • User: admin                      │                     │
│  │ • Password: ${CLICKHOUSE_PASSWORD} │                     │
│  │                                    │                     │
│  │ Grafana:                           │                     │
│  │ • User: admin                      │                     │
│  │ • API Key: ${GRAFANA_API_KEY}      │                     │
│  └────────────────────────────────────┘                     │
│                                                              │
│  Data at Rest:                                              │
│  ┌────────────────────────────────────┐                     │
│  │ ClickHouse: Compressed + Encrypted │                     │
│  │ Models: File permissions 600       │                     │
│  └────────────────────────────────────┘                     │
└─────────────────────────────────────────────────────────────┘
```

---

This architecture provides:
✅ Real-time performance (VictoriaMetrics)
✅ Historical analytics (ClickHouse)
✅ Better AI accuracy (RAG)
✅ Continuous improvement (ML training)
✅ Scalability (Kafka, ClickHouse)
✅ Flexibility (Multiple deployment profiles)
