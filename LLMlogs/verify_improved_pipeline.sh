#!/bin/bash
# =======================================================================
# SentinelLLM - Pipeline Verification Script
# =======================================================================
# Verifies that all components of the improved ClickHouse pipeline are
# working correctly.
# =======================================================================

set +e  # Don't exit on error (we want to check all components)

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m'

echo "======================================================================="
echo -e "${BLUE}🔍 SentinelLLM Pipeline Verification${NC}"
echo "======================================================================="
echo ""

# Track results
TOTAL_CHECKS=0
PASSED_CHECKS=0

# Helper function to check status
check_status() {
    TOTAL_CHECKS=$((TOTAL_CHECKS + 1))
    if [ $1 -eq 0 ]; then
        echo -e "${GREEN}✅ PASS${NC}: $2"
        PASSED_CHECKS=$((PASSED_CHECKS + 1))
        return 0
    else
        echo -e "${RED}❌ FAIL${NC}: $2"
        if [ -n "$3" ]; then
            echo "   Error: $3"
        fi
        return 1
    fi
}

# =======================================================================
# 1. Check Docker Containers
# =======================================================================
echo -e "${YELLOW}1. Checking Docker Containers...${NC}"
echo ""

# ClickHouse
docker ps | grep -q sentinel-clickhouse
check_status $? "ClickHouse container running"

# ClickHouse Writer
docker ps | grep -q sentinel-clickhouse-writer
check_status $? "ClickHouse Writer container running"

# Lightweight Classifier
docker ps | grep -q sentinel-lightweight-classifier
check_status $? "Lightweight Classifier container running"

# Kafka
docker ps | grep -q sentinel-kafka
check_status $? "Kafka container running"

echo ""

# =======================================================================
# 2. Check ClickHouse Connection
# =======================================================================
echo -e "${YELLOW}2. Checking ClickHouse Connection...${NC}"
echo ""

# Test connection
RESULT=$(docker exec sentinel-clickhouse clickhouse-client --query "SELECT 1" 2>&1)
check_status $? "ClickHouse connection" "$RESULT"

# Check database
RESULT=$(docker exec sentinel-clickhouse clickhouse-client --query "SELECT count() FROM system.databases WHERE name = 'default'" 2>&1)
if [ "$RESULT" = "1" ]; then
    check_status 0 "ClickHouse database 'default' exists"
else
    check_status 1 "ClickHouse database 'default' exists" "$RESULT"
fi

echo ""

# =======================================================================
# 3. Check ClickHouse Tables
# =======================================================================
echo -e "${YELLOW}3. Checking ClickHouse Tables...${NC}"
echo ""

# Check tables
TABLES=("raw_logs" "classified_logs" "metrics" "anomalies")

for table in "${TABLES[@]}"; do
    RESULT=$(docker exec sentinel-clickhouse clickhouse-client --query "EXISTS TABLE $table" 2>&1)
    if [ "$RESULT" = "1" ]; then
        check_status 0 "Table '$table' exists"
        
        # Get row count
        COUNT=$(docker exec sentinel-clickhouse clickhouse-client --query "SELECT count() FROM $table" 2>&1)
        echo "   📊 Rows in $table: $COUNT"
    else
        check_status 1 "Table '$table' exists" "$RESULT"
    fi
done

echo ""

# =======================================================================
# 4. Check Materialized Views
# =======================================================================
echo -e "${YELLOW}4. Checking Materialized Views...${NC}"
echo ""

MVS=("metrics_from_logs_mv" "incidents_mv" "error_rate_mv" "anomaly_count_mv")

for mv in "${MVS[@]}"; do
    RESULT=$(docker exec sentinel-clickhouse clickhouse-client --query "EXISTS TABLE $mv" 2>&1)
    if [ "$RESULT" = "1" ]; then
        check_status 0 "Materialized view '$mv' exists"
    else
        check_status 1 "Materialized view '$mv' exists" "View not found"
    fi
done

echo ""

# =======================================================================
# 5. Check Data Ingestion
# =======================================================================
echo -e "${YELLOW}5. Checking Data Ingestion...${NC}"
echo ""

# Check if raw_logs has recent data (last 5 minutes)
RECENT_LOGS=$(docker exec sentinel-clickhouse clickhouse-client --query \
    "SELECT count() FROM raw_logs WHERE timestamp >= now() - INTERVAL 5 MINUTE" 2>&1)

if [ "$RECENT_LOGS" -gt 0 ]; then
    check_status 0 "Recent raw logs found (last 5 min): $RECENT_LOGS"
else
    check_status 1 "Recent raw logs found (last 5 min)" "No recent logs. Is the log producer running?"
fi

# Check if classified_logs has recent data
RECENT_CLASSIFIED=$(docker exec sentinel-clickhouse clickhouse-client --query \
    "SELECT count() FROM classified_logs WHERE timestamp >= now() - INTERVAL 5 MINUTE" 2>&1)

if [ "$RECENT_CLASSIFIED" -gt 0 ]; then
    check_status 0 "Recent classified logs found (last 5 min): $RECENT_CLASSIFIED"
else
    echo -e "${YELLOW}⚠️  WARNING${NC}: No recent classified logs. Classifier may still be processing."
fi

# Check if metrics has recent data
RECENT_METRICS=$(docker exec sentinel-clickhouse clickhouse-client --query \
    "SELECT count() FROM metrics WHERE timestamp >= now() - INTERVAL 5 MINUTE" 2>&1)

if [ "$RECENT_METRICS" -gt 0 ]; then
    check_status 0 "Recent metrics found (last 5 min): $RECENT_METRICS"
else
    echo -e "${YELLOW}⚠️  WARNING${NC}: No recent metrics. Writer may still be processing."
fi

echo ""

# =======================================================================
# 6. Check Service Logs for Errors
# =======================================================================
echo -e "${YELLOW}6. Checking Service Logs for Errors...${NC}"
echo ""

# Check ClickHouse Writer logs
WRITER_ERRORS=$(docker logs sentinel-clickhouse-writer 2>&1 | grep -i "error\|fail\|exception" | wc -l)
if [ "$WRITER_ERRORS" -eq 0 ]; then
    check_status 0 "ClickHouse Writer has no errors"
else
    echo -e "${YELLOW}⚠️  WARNING${NC}: ClickHouse Writer has $WRITER_ERRORS error messages"
    echo "   Run: docker logs sentinel-clickhouse-writer"
fi

# Check Lightweight Classifier logs
CLASSIFIER_ERRORS=$(docker logs sentinel-lightweight-classifier 2>&1 | grep -i "error\|fail\|exception" | wc -l)
if [ "$CLASSIFIER_ERRORS" -eq 0 ]; then
    check_status 0 "Lightweight Classifier has no errors"
else
    echo -e "${YELLOW}⚠️  WARNING${NC}: Lightweight Classifier has $CLASSIFIER_ERRORS error messages"
    echo "   Run: docker logs sentinel-lightweight-classifier"
fi

echo ""

# =======================================================================
# 7. Test Query Performance
# =======================================================================
echo -e "${YELLOW}7. Testing Query Performance...${NC}"
echo ""

# Test aggregation query
START_TIME=$(date +%s%N)
RESULT=$(docker exec sentinel-clickhouse clickhouse-client --query \
    "SELECT source, count() as cnt FROM raw_logs GROUP BY source ORDER BY cnt DESC LIMIT 10" 2>&1)
END_TIME=$(date +%s%N)
DURATION=$(( (END_TIME - START_TIME) / 1000000 ))  # Convert to ms

if [ $? -eq 0 ]; then
    check_status 0 "Aggregation query executed successfully (${DURATION}ms)"
    echo "   Top sources:"
    echo "$RESULT" | sed 's/^/      /'
else
    check_status 1 "Aggregation query executed" "$RESULT"
fi

echo ""

# =======================================================================
# 8. Check Classification Quality
# =======================================================================
echo -e "${YELLOW}8. Checking Classification Quality...${NC}"
echo ""

# Get classification distribution
CLASSIFICATION_DIST=$(docker exec sentinel-clickhouse clickhouse-client --query \
    "SELECT classification, count() as cnt FROM classified_logs GROUP BY classification ORDER BY cnt DESC FORMAT CSV" 2>&1)

if [ $? -eq 0 ]; then
    check_status 0 "Classification distribution retrieved"
    echo "   Distribution:"
    echo "$CLASSIFICATION_DIST" | sed 's/^/      /'
else
    echo -e "${YELLOW}⚠️  WARNING${NC}: Could not retrieve classification distribution"
fi

# Check average confidence
AVG_CONFIDENCE=$(docker exec sentinel-clickhouse clickhouse-client --query \
    "SELECT avg(confidence) FROM classified_logs" 2>&1)

if [ $? -eq 0 ]; then
    echo "   📊 Average Confidence: $AVG_CONFIDENCE"
fi

echo ""

# =======================================================================
# Summary
# =======================================================================
echo "======================================================================="
echo -e "${BLUE}📊 Verification Summary${NC}"
echo "======================================================================="
echo ""
echo "   Tests Passed: $PASSED_CHECKS / $TOTAL_CHECKS"
echo ""

if [ $PASSED_CHECKS -eq $TOTAL_CHECKS ]; then
    echo -e "${GREEN}✅ All checks passed! Pipeline is working correctly.${NC}"
    EXIT_CODE=0
elif [ $PASSED_CHECKS -gt $(($TOTAL_CHECKS / 2)) ]; then
    echo -e "${YELLOW}⚠️  Some checks failed, but core functionality is working.${NC}"
    echo "   Review the failures above and check service logs."
    EXIT_CODE=1
else
    echo -e "${RED}❌ Multiple checks failed. Pipeline may not be working correctly.${NC}"
    echo "   Please review the setup and check service logs."
    EXIT_CODE=2
fi

echo ""
echo "======================================================================="
echo ""

echo "🔧 Troubleshooting Commands:"
echo "   - View writer logs:      docker logs -f sentinel-clickhouse-writer"
echo "   - View classifier logs:  docker logs -f sentinel-lightweight-classifier"
echo "   - Query ClickHouse:      docker exec -it sentinel-clickhouse clickhouse-client"
echo "   - Check all logs:        docker-compose logs"
echo ""

exit $EXIT_CODE
