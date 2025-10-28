#!/bin/bash

# ================================wait_for_service() {
    local service=$1
    local max_attempts=30
    local attempt=1
    
    print_step "Waiting for $service to be ready..."
    
    while [ $attempt -le $max_attempts ]; do
        if docker compose exec -T $service echo "OK" > /dev/null 2>&1; then===================================
# SentinelLLM Hybrid Architecture Startup Script
# ============================================================================
# Starts the complete hybrid system with proper initialization sequence
# ============================================================================

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PROFILE="${1:-hybrid}"  # Default to hybrid profile
WAIT_TIME=30

# ============================================================================
# Helper Functions
# ============================================================================

print_header() {
    echo -e "\n${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    echo -e "${BLUE}   $1${NC}"
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}\n"
}

print_step() {
    echo -e "${GREEN}▶${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

print_error() {
    echo -e "${RED}✗${NC} $1"
}

print_success() {
    echo -e "${GREEN}✓${NC} $1"
}

wait_for_service() {
    local service=$1
    local max_attempts=30
    local attempt=0
    
    print_step "Waiting for $service to be ready..."
    
    while [ $attempt -lt $max_attempts ]; do
        if docker compose exec -T $service echo "OK" > /dev/null 2>&1; then
            print_success "$service is ready!"
            return 0
        fi
        attempt=$((attempt + 1))
        echo -n "."
        sleep 2
    done
    
    print_error "$service failed to start!"
    return 1
}

check_clickhouse_health() {
    print_step "Checking ClickHouse health..."
    
    if docker compose exec -T clickhouse clickhouse-client --query "SELECT 1" > /dev/null 2>&1; then
        print_success "ClickHouse is healthy!"
        return 0
    else
        print_error "ClickHouse health check failed!"
        return 1
    fi
}

initialize_clickhouse_schema() {
    print_step "Initializing ClickHouse schema..."
    
    if [ -f "clickhouse_schema_hybrid.sql" ]; then
        docker compose exec -T clickhouse clickhouse-client --multiquery < clickhouse_schema_hybrid.sql
        print_success "ClickHouse schema initialized!"
    else
        print_warning "Schema file not found, skipping initialization"
    fi
}

# ============================================================================
# Main Deployment Sequence
# ============================================================================

print_header "SENTINELLM HYBRID ARCHITECTURE DEPLOYMENT"

echo "Profile: $PROFILE"
echo "Wait time: $WAIT_TIME seconds between stages"
echo ""

# ============================================================================
# Stage 1: Infrastructure
# ============================================================================

print_header "STAGE 1: Starting Core Infrastructure"

print_step "Starting Zookeeper and Kafka..."
docker compose up -d zookeeper kafka

print_step "Waiting for Kafka to be ready..."
sleep $WAIT_TIME

print_success "Core infrastructure started!"

# ============================================================================
# Stage 2: Storage and Metrics
# ============================================================================

print_header "STAGE 2: Starting Storage and Metrics Services"

print_step "Starting VictoriaMetrics..."
docker compose up -d victoria-metrics

if [ "$PROFILE" != "minimal" ]; then
    print_step "Starting ClickHouse..."
    docker compose --profile $PROFILE up -d clickhouse
    
    # Wait for ClickHouse
    sleep 20
    wait_for_service clickhouse
    check_clickhouse_health
    
    # Initialize schema
    initialize_clickhouse_schema
fi

print_success "Storage services started!"

# ============================================================================
# Stage 3: Visualization
# ============================================================================

print_header "STAGE 3: Starting Visualization"

print_step "Starting Grafana..."
docker compose up -d grafana

print_step "Waiting for Grafana to be ready..."
sleep 15

print_success "Grafana started at http://localhost:3000"

# ============================================================================
# Stage 4: Data Processing
# ============================================================================

print_header "STAGE 4: Starting Data Processing Services"

if [ "$PROFILE" == "hybrid" ] || [ "$PROFILE" == "full" ]; then
    print_step "Starting Hybrid Log Consumer (dual-write)..."
    docker compose --profile $PROFILE up -d hybrid-log-consumer
    
    print_step "Starting Enhanced Qwen Consumer (with RAG)..."
    docker compose --profile $PROFILE up -d enhanced-qwen-consumer
    
    sleep 10
    print_success "Hybrid services started!"
elif [ "$PROFILE" == "clickhouse" ]; then
    print_step "Starting ClickHouse Writer..."
    docker compose --profile clickhouse up -d clickhouse-writer
    
    print_step "Starting standard log consumer..."
    docker compose up -d log-consumer
    
    print_success "ClickHouse services started!"
else
    print_step "Starting standard log consumer..."
    docker compose up -d log-consumer
    
    print_success "Standard services started!"
fi

# ============================================================================
# Stage 5: Anomaly Detection
# ============================================================================

print_header "STAGE 5: Starting Anomaly Detection"

print_step "Starting anomaly detector..."
docker compose up -d anomaly-detector

print_success "Anomaly detector started!"

# ============================================================================
# Stage 6: Log Production
# ============================================================================

print_header "STAGE 6: Starting Log Production"

read -p "Start log producer? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_step "Starting log producer..."
    docker compose up -d log-producer
    print_success "Log producer started!"
fi

# ============================================================================
# Status Summary
# ============================================================================

print_header "DEPLOYMENT SUMMARY"

echo -e "${GREEN}✓${NC} All services started successfully!"
echo ""
echo "Access Points:"
echo "  • Grafana:         http://localhost:3000 (admin/admin)"
echo "  • VictoriaMetrics: http://localhost:8428"

if [ "$PROFILE" != "minimal" ]; then
    echo "  • ClickHouse HTTP: http://localhost:8123"
    echo "  • ClickHouse Native: localhost:9000"
fi

echo ""
echo "Service Status:"
docker compose ps

echo ""
print_header "NEXT STEPS"

echo "1. View logs:"
echo "   docker compose logs -f hybrid-log-consumer"
echo ""
echo "2. Check ClickHouse data:"
echo "   docker compose exec clickhouse clickhouse-client --query 'SELECT count() FROM sentinellm.raw_logs'"
echo ""
echo "3. Query analytics:"
echo "   See clickhouse_analytics_queries.sql for examples"
echo ""
echo "4. Train models (after 24h of data):"
echo "   docker compose run --rm xgboost-trainer"
echo ""
echo "5. Monitor in Grafana:"
echo "   http://localhost:3000"
echo ""

if [ "$PROFILE" == "hybrid" ] || [ "$PROFILE" == "full" ]; then
    print_warning "RAG Feature Note:"
    echo "   RAG works best after 24 hours of historical data."
    echo "   Monitor effectiveness with:"
    echo "   docker compose logs enhanced-qwen-consumer | grep 'RAG'"
fi

print_header "DEPLOYMENT COMPLETE! 🚀"
