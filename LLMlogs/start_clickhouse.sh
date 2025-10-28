#!/bin/bash

# ClickHouse Quick Start Script for SentinelLLM
# This script starts the complete system with ClickHouse integration

set -e

echo "🚀 SentinelLLM with ClickHouse - Quick Start"
echo "============================================="
echo ""

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo -e "${RED}❌ Error: Docker is not running${NC}"
    echo "Please start Docker and try again"
    exit 1
fi

echo -e "${GREEN}✅ Docker is running${NC}"

# Check if docker-compose is available
if ! command -v docker-compose &> /dev/null; then
    echo -e "${RED}❌ Error: docker-compose not found${NC}"
    echo "Please install docker-compose and try again"
    exit 1
fi

echo -e "${GREEN}✅ docker-compose is available${NC}"
echo ""

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo -e "${YELLOW}📝 Creating .env file...${NC}"
    cat > .env << 'EOF'
# ClickHouse Configuration
CLICKHOUSE_HOST=clickhouse
CLICKHOUSE_PORT=9000
CLICKHOUSE_USER=default
CLICKHOUSE_PASSWORD=
CLICKHOUSE_DATABASE=sentinel_logs
CLICKHOUSE_BATCH_SIZE=1000
CLICKHOUSE_FLUSH_INTERVAL=10

# Kafka Configuration
KAFKA_BROKER=kafka:9093
CLASSIFIED_LOGS_TOPIC=classified-logs
ANOMALIES_TOPIC=anomalies

# Other configurations
PYTHONUNBUFFERED=1
EOF
    echo -e "${GREEN}✅ Created .env file${NC}"
else
    echo -e "${GREEN}✅ .env file already exists${NC}"
fi

echo ""
echo "🏗️  Building and starting services..."
echo "This may take a few minutes on first run..."
echo ""

# Stop any existing services
docker-compose --profile clickhouse down 2>/dev/null || true

# Start core services first
echo -e "${YELLOW}Starting Kafka and Zookeeper...${NC}"
docker-compose up -d zookeeper kafka

# Wait for Kafka to be ready
echo "⏳ Waiting for Kafka to be ready..."
sleep 20

# Start VictoriaMetrics and Grafana
echo -e "${YELLOW}Starting VictoriaMetrics and Grafana...${NC}"
docker-compose up -d victoria-metrics grafana

sleep 5

# Start ClickHouse services
echo -e "${YELLOW}Starting ClickHouse...${NC}"
docker-compose --profile clickhouse up -d clickhouse

# Wait for ClickHouse to be ready
echo "⏳ Waiting for ClickHouse to be ready..."
for i in {1..30}; do
    if docker exec sentinel-clickhouse clickhouse-client --query "SELECT 1" > /dev/null 2>&1; then
        echo -e "${GREEN}✅ ClickHouse is ready${NC}"
        break
    fi
    if [ $i -eq 30 ]; then
        echo -e "${RED}❌ ClickHouse failed to start${NC}"
        echo "Check logs: docker logs sentinel-clickhouse"
        exit 1
    fi
    sleep 2
done

# Start ClickHouse writer
echo -e "${YELLOW}Starting ClickHouse writer...${NC}"
docker-compose --profile clickhouse up -d clickhouse-writer

sleep 5

# Start log producer and consumer
echo -e "${YELLOW}Starting log processing services...${NC}"
docker-compose up -d log-producer log-consumer

sleep 5

echo ""
echo "============================================="
echo -e "${GREEN}✅ All services started successfully!${NC}"
echo "============================================="
echo ""

# Show service status
echo "📊 Service Status:"
docker-compose ps

echo ""
echo "🌐 Access Points:"
echo "  - Grafana:          http://localhost:3000 (admin/admin)"
echo "  - VictoriaMetrics:  http://localhost:8428"
echo "  - ClickHouse HTTP:  http://localhost:8123"
echo "  - ClickHouse TCP:   localhost:9000"
echo ""

echo "📝 ClickHouse Quick Commands:"
echo ""
echo "  # Access ClickHouse client:"
echo "  docker exec -it sentinel-clickhouse clickhouse-client --database sentinel_logs"
echo ""
echo "  # View ClickHouse writer logs:"
echo "  docker logs -f sentinel-clickhouse-writer"
echo ""
echo "  # Check log count:"
echo "  docker exec sentinel-clickhouse clickhouse-client --query \"SELECT count() FROM sentinel_logs.logs\""
echo ""
echo "  # Run analytics:"
echo "  source venv/bin/activate && python clickhouse_analytics.py"
echo ""

echo "📚 Documentation:"
echo "  - ClickHouse Guide: CLICKHOUSE_GUIDE.md"
echo "  - SQL Examples:     clickhouse_queries.sql"
echo ""

echo "🔍 Monitoring:"
echo ""
echo "  # Watch ClickHouse writer in action:"
echo "  docker logs -f sentinel-clickhouse-writer"
echo ""
echo "  # Check database size:"
echo "  docker exec sentinel-clickhouse clickhouse-client --query \"SELECT formatReadableSize(sum(bytes_on_disk)) as size FROM system.parts WHERE database = 'sentinel_logs' AND active\""
echo ""

echo "⏹️  To stop all services:"
echo "  docker-compose --profile clickhouse down"
echo ""

echo -e "${GREEN}🎉 Setup complete! Logs are being collected and stored in ClickHouse.${NC}"
echo ""
echo "💡 Tip: Wait a few minutes for data to accumulate, then run analytics:"
echo "   python clickhouse_analytics.py"
echo ""
