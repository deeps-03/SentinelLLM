#!/bin/bash
# =======================================================================
# SentinelLLM - Improved ClickHouse Pipeline Startup Script
# =======================================================================
# This script starts the improved ClickHouse-centric pipeline:
# - ClickHouse (raw logs + metrics storage)
# - Lightweight Classifier (batch classification)
# - ClickHouse Writer (Kafka → ClickHouse)
# - Grafana (dashboards)
# =======================================================================

set -e  # Exit on error

echo "🚀 Starting SentinelLLM Improved ClickHouse Pipeline..."
echo ""

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Change to script directory
cd "$(dirname "$0")"

# =======================================================================
# Step 1: Create Schema in ClickHouse
# =======================================================================
echo -e "${YELLOW}📊 Step 1: Setting up ClickHouse schema...${NC}"

# Start ClickHouse first
docker-compose --profile clickhouse up -d clickhouse

echo "⏳ Waiting for ClickHouse to be ready (30 seconds)..."
sleep 30

# Execute schema creation
echo "Creating tables..."
docker exec sentinel-clickhouse clickhouse-client --multiquery < clickhouse_schema_improved.sql

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ ClickHouse schema created successfully!${NC}"
else
    echo -e "${RED}❌ Failed to create ClickHouse schema. Please check clickhouse_schema_improved.sql${NC}"
    exit 1
fi

echo ""

# =======================================================================
# Step 2: Start Core Services
# =======================================================================
echo -e "${YELLOW}🔧 Step 2: Starting core services (Kafka, Loki)...${NC}"

docker-compose up -d kafka loki

echo "⏳ Waiting for Kafka to be ready (20 seconds)..."
sleep 20

echo -e "${GREEN}✅ Core services started!${NC}"
echo ""

# =======================================================================
# Step 3: Start ClickHouse Writer
# =======================================================================
echo -e "${YELLOW}📝 Step 3: Starting ClickHouse Writer...${NC}"

# Rebuild with new code
docker-compose build clickhouse-writer

docker-compose --profile clickhouse up -d clickhouse-writer

echo "⏳ Waiting for writer to initialize (10 seconds)..."
sleep 10

echo -e "${GREEN}✅ ClickHouse Writer started!${NC}"
echo ""

# =======================================================================
# Step 4: Start Lightweight Classifier
# =======================================================================
echo -e "${YELLOW}🤖 Step 4: Starting Lightweight Classifier Agent...${NC}"

# Build the classifier
docker-compose build lightweight-classifier

docker-compose --profile clickhouse up -d lightweight-classifier

echo "⏳ Waiting for classifier to initialize (10 seconds)..."
sleep 10

echo -e "${GREEN}✅ Lightweight Classifier started!${NC}"
echo ""

# =======================================================================
# Step 5: Start Log Producers (Optional)
# =======================================================================
echo -e "${YELLOW}📡 Step 5: Starting log producers...${NC}"

docker-compose up -d log-producer

echo -e "${GREEN}✅ Log producers started!${NC}"
echo ""

# =======================================================================
# Step 6: Start Grafana (Optional)
# =======================================================================
echo -e "${YELLOW}📊 Step 6: Starting Grafana (optional)...${NC}"

read -p "Do you want to start Grafana? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    docker-compose up -d grafana
    echo -e "${GREEN}✅ Grafana started on http://localhost:3000${NC}"
    echo "   Default credentials: admin/admin"
    echo "   Import grafana-clickhouse-dashboard.json for ClickHouse dashboards"
else
    echo "⏭️  Skipping Grafana"
fi

echo ""

# =======================================================================
# Step 7: Summary
# =======================================================================
echo "======================================================================="
echo -e "${GREEN}🎉 SentinelLLM Improved ClickHouse Pipeline Started!${NC}"
echo "======================================================================="
echo ""
echo "📊 Services Running:"
echo "   - ClickHouse:           http://localhost:8123"
echo "   - ClickHouse Writer:    Container running"
echo "   - Lightweight Classifier: Container running"
echo "   - Kafka:                kafka:9093"
echo "   - Loki:                 http://localhost:3100"
echo ""
echo "🔍 Next Steps:"
echo "   1. Verify setup:        ./verify_improved_pipeline.sh"
echo "   2. View logs:           docker-compose logs -f lightweight-classifier"
echo "   3. Query ClickHouse:    docker exec sentinel-clickhouse clickhouse-client"
echo "   4. Check metrics:       python clickhouse_analytics.py"
echo ""
echo "📈 Data Flow:"
echo "   Logs → Loki → Kafka → ClickHouse (raw_logs)"
echo "                             ↓"
echo "                    Lightweight Classifier"
echo "                             ↓"
echo "                    ClickHouse (classified_logs)"
echo "                             ↓"
echo "                    Metrics (SummingMergeTree)"
echo "                             ↓"
echo "                    Grafana Dashboards"
echo ""
echo "======================================================================="
echo ""

# Optional: Show container status
echo "📦 Container Status:"
docker-compose ps

echo ""
echo -e "${GREEN}✅ Setup complete! The pipeline is now running.${NC}"
echo ""
