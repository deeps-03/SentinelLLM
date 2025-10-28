#!/bin/bash

# ============================================================================
# SentinelLLM - Complete Pipeline Startup
# ============================================================================
# This script starts the ENTIRE working pipeline with all components
# ============================================================================

set -e  # Exit on error

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
MAGENTA='\033[0;35m'
CYAN='\033[0;36m'
NC='\033[0m'

# Configuration
COMPOSE_CMD="docker compose"
WORK_DIR="/home/indresh/SentinelLLM/LLMlogs"

# ============================================================================
# Helper Functions
# ============================================================================

print_header() {
    echo -e "\n${MAGENTA}═══════════════════════════════════════════════════════════════${NC}"
    echo -e "${MAGENTA}   $1${NC}"
    echo -e "${MAGENTA}═══════════════════════════════════════════════════════════════${NC}\n"
}

print_step() {
    echo -e "${GREEN}▶${NC} $1"
}

print_info() {
    echo -e "${CYAN}ℹ${NC} $1"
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
    local max_attempts=60
    local attempt=1
    
    print_step "Waiting for $service..."
    
    while [ $attempt -le $max_attempts ]; do
        if $COMPOSE_CMD exec -T $service echo "OK" > /dev/null 2>&1; then
            print_success "$service is ready!"
            return 0
        fi
        echo -n "."
        sleep 2
        attempt=$((attempt + 1))
    done
    
    print_error "$service failed to start!"
    return 1
}

check_clickhouse() {
    if $COMPOSE_CMD exec -T clickhouse clickhouse-client --query "SELECT 1" > /dev/null 2>&1; then
        print_success "ClickHouse is responding to queries"
        return 0
    fi
    return 1
}

# ============================================================================
# Main Execution
# ============================================================================

cd $WORK_DIR

print_header "🚀 SentinelLLM Complete Pipeline Startup"

echo -e "${CYAN}"
echo "This will start:"
echo "  ✓ Kafka & Zookeeper (message streaming)"
echo "  ✓ ClickHouse (historical storage)"
echo "  ✓ VictoriaMetrics (real-time metrics)"
echo "  ✓ Grafana (visualization)"
echo "  ✓ Hybrid Log Consumer (dual-write)"
echo "  ✓ Enhanced Qwen (AI with RAG)"
echo "  ✓ Anomaly Detector"
echo "  ✓ Log Producer (synthetic logs)"
echo "  ✓ Notifier (alerts)"
echo -e "${NC}\n"

read -p "Continue? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    print_warning "Startup cancelled."
    exit 0
fi

# ============================================================================
# Step 1: Cleanup
# ============================================================================

print_header "Step 1: Cleanup Old Containers"

print_step "Stopping any existing containers..."
$COMPOSE_CMD down --remove-orphans 2>/dev/null || true

print_step "Cleaning up volumes (if needed)..."
# Uncomment next line to do a full clean (WARNING: deletes all data)
# docker volume prune -f

print_success "Cleanup complete"

# ============================================================================
# Step 2: Start Infrastructure
# ============================================================================

print_header "Step 2: Starting Core Infrastructure"

print_step "Starting Zookeeper..."
$COMPOSE_CMD up -d zookeeper
sleep 5

print_step "Starting Kafka..."
$COMPOSE_CMD up -d kafka
wait_for_service kafka

print_step "Starting ClickHouse..."
$COMPOSE_CMD --profile hybrid up -d clickhouse
wait_for_service clickhouse

# Wait for ClickHouse to be fully ready (it needs time to initialize)
print_step "Waiting for ClickHouse to be fully initialized..."
sleep 15
MAX_ATTEMPTS=30
ATTEMPT=1
while [ $ATTEMPT -le $MAX_ATTEMPTS ]; do
    if check_clickhouse; then
        break
    fi
    echo -n "."
    sleep 2
    ATTEMPT=$((ATTEMPT + 1))
done
echo ""

print_step "Starting VictoriaMetrics..."
$COMPOSE_CMD up -d victoria-metrics
wait_for_service victoria-metrics

print_success "Core infrastructure is running"

# ============================================================================
# Step 3: Initialize ClickHouse Schema
# ============================================================================

print_header "Step 3: Initialize ClickHouse Database"

if [ -f "clickhouse_schema_hybrid.sql" ]; then
    print_step "Loading database schema..."
    
    # Check if database already exists
    DB_EXISTS=$($COMPOSE_CMD exec -T clickhouse clickhouse-client --query \
        "SELECT count() FROM system.databases WHERE name = 'sentinellm'" 2>/dev/null || echo "0")
    
    if [ "$DB_EXISTS" = "0" ]; then
        print_info "Creating fresh database..."
        $COMPOSE_CMD exec -T clickhouse clickhouse-client --multiquery < clickhouse_schema_hybrid.sql
        print_success "Database schema created"
    else
        print_warning "Database 'sentinellm' already exists - skipping schema creation"
        print_info "To recreate, run: docker compose exec clickhouse clickhouse-client --query 'DROP DATABASE sentinellm'"
    fi
else
    print_error "Schema file 'clickhouse_schema_hybrid.sql' not found!"
    exit 1
fi

# ============================================================================
# Step 4: Start Processing Services
# ============================================================================

print_header "Step 4: Starting Log Processing Services"

print_step "Starting Hybrid Log Consumer (dual-write)..."
$COMPOSE_CMD --profile hybrid up -d hybrid-log-consumer
sleep 5

print_step "Starting Enhanced Qwen Consumer (with RAG)..."
$COMPOSE_CMD --profile hybrid up -d enhanced-qwen-consumer
sleep 5

print_step "Starting Anomaly Detector..."
$COMPOSE_CMD up -d anomaly-detector
sleep 3

print_success "Processing services started"

# ============================================================================
# Step 5: Start Visualization
# ============================================================================

print_header "Step 5: Starting Visualization & Monitoring"

print_step "Starting Grafana..."
$COMPOSE_CMD up -d grafana
wait_for_service grafana

print_step "Starting Notifier..."
$COMPOSE_CMD up -d notifier
sleep 3

print_success "Monitoring services started"

# ============================================================================
# Step 6: Start Log Production
# ============================================================================

print_header "Step 6: Starting Log Production"

print_step "Starting Log Producer (synthetic logs)..."
$COMPOSE_CMD up -d log-producer

print_success "Log producer started"

# ============================================================================
# Step 7: Verification
# ============================================================================

print_header "Step 7: System Verification"

sleep 10

print_step "Checking service status..."
echo ""
$COMPOSE_CMD ps

echo ""
print_step "Checking Kafka topics..."
TOPICS=$($COMPOSE_CMD exec -T kafka kafka-topics --bootstrap-server localhost:9092 --list 2>/dev/null || echo "ERROR")
if [ "$TOPICS" != "ERROR" ]; then
    echo "$TOPICS" | grep -E "(raw-logs|classified-logs|anomalies)" && print_success "Kafka topics created" || print_warning "Waiting for topics..."
fi

echo ""
print_step "Checking ClickHouse data..."
LOGS_COUNT=$($COMPOSE_CMD exec -T clickhouse clickhouse-client --query \
    "SELECT count() FROM sentinellm.raw_logs" 2>/dev/null || echo "0")
print_info "Logs in ClickHouse: $LOGS_COUNT (should increase soon)"

echo ""
print_step "Checking VictoriaMetrics..."
VM_STATUS=$(curl -s http://localhost:8428/health 2>/dev/null || echo "DOWN")
if [ "$VM_STATUS" = "OK" ]; then
    print_success "VictoriaMetrics is healthy"
else
    print_warning "VictoriaMetrics status: $VM_STATUS"
fi

# ============================================================================
# Step 8: Post-Startup Information
# ============================================================================

print_header "✅ Pipeline Started Successfully!"

echo -e "${GREEN}Access Points:${NC}"
echo "  📊 Grafana:          http://localhost:3000 (admin/admin)"
echo "  💾 ClickHouse:       http://localhost:8123 (queries)"
echo "  📈 VictoriaMetrics:  http://localhost:8428"
echo ""

echo -e "${CYAN}Useful Commands:${NC}"
echo ""
echo -e "${YELLOW}Monitor Logs:${NC}"
echo "  docker compose logs -f hybrid-log-consumer  # Dual-write logs"
echo "  docker compose logs -f enhanced-qwen-consumer  # AI classification"
echo "  docker compose logs -f log-producer  # Generated logs"
echo "  docker compose logs -f anomaly-detector  # Anomaly detection"
echo ""

echo -e "${YELLOW}Check Data:${NC}"
echo "  # ClickHouse query"
echo "  docker compose exec clickhouse clickhouse-client --query \\"
echo "    'SELECT count() FROM sentinellm.raw_logs'"
echo ""
echo "  # Check classifications"
echo "  docker compose exec clickhouse clickhouse-client --query \\"
echo "    'SELECT classification, count() as cnt FROM sentinellm.classified_logs GROUP BY classification'"
echo ""
echo "  # View recent errors"
echo "  docker compose exec clickhouse clickhouse-client --query \\"
echo "    'SELECT timestamp, message FROM sentinellm.classified_logs WHERE classification = '\''error'\'' ORDER BY timestamp DESC LIMIT 10'"
echo ""

echo -e "${YELLOW}RAG Context Check:${NC}"
echo "  docker compose logs enhanced-qwen-consumer | grep -i 'RAG\|context'"
echo ""

echo -e "${YELLOW}Train ML Model (after 24 hours of data):${NC}"
echo "  docker compose run --rm xgboost-trainer"
echo ""

echo -e "${YELLOW}Stop Everything:${NC}"
echo "  docker compose --profile hybrid down"
echo ""

echo -e "${GREEN}Next Steps:${NC}"
echo "  1. Wait 2-3 minutes for logs to flow through the pipeline"
echo "  2. Open Grafana and import dashboards from:"
echo "     - grafana-dashboard.json (VictoriaMetrics)"
echo "     - grafana-clickhouse-dashboard.json (ClickHouse)"
echo "  3. Check ClickHouse data accumulation"
echo "  4. After 24 hours, train your first ML model"
echo ""

print_success "Pipeline is now running! 🎉"
echo ""

# Watch logs for 30 seconds
print_info "Watching hybrid-log-consumer for 30 seconds..."
echo ""
timeout 30 $COMPOSE_CMD logs -f --tail=20 hybrid-log-consumer || true

echo ""
print_success "Startup complete. Happy monitoring! 🚀"
