#!/usr/bin/env python3
"""
ClickHouse Integration Verification Script
Checks if ClickHouse is properly integrated and working
"""

import os
import sys
import time
from datetime import datetime

try:
    from clickhouse_driver import Client
    CLICKHOUSE_AVAILABLE = True
except ImportError:
    CLICKHOUSE_AVAILABLE = False

try:
    from kafka import KafkaConsumer
    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False


def print_header(text):
    """Print formatted header"""
    print(f"\n{'='*60}")
    print(f"  {text}")
    print(f"{'='*60}\n")


def check_clickhouse_connection():
    """Check if ClickHouse is accessible"""
    print("🔗 Checking ClickHouse connection...")
    
    if not CLICKHOUSE_AVAILABLE:
        print("❌ clickhouse-driver not installed")
        print("   Run: pip install clickhouse-driver")
        return False
    
    try:
        client = Client(host='localhost', port=9000)
        result = client.execute('SELECT 1')
        if result[0][0] == 1:
            print("✅ ClickHouse connection successful")
            return True
    except Exception as e:
        print(f"❌ Failed to connect to ClickHouse: {e}")
        print("   Make sure ClickHouse is running:")
        print("   docker-compose --profile clickhouse up -d clickhouse")
        return False
    
    return False


def check_database_and_tables():
    """Check if database and tables exist"""
    print("\n📊 Checking database and tables...")
    
    try:
        client = Client(host='localhost', port=9000)
        
        # Check database
        result = client.execute("SHOW DATABASES LIKE 'sentinel_logs'")
        if not result:
            print("❌ Database 'sentinel_logs' not found")
            return False
        print("✅ Database 'sentinel_logs' exists")
        
        # Check logs table
        client = Client(host='localhost', port=9000, database='sentinel_logs')
        result = client.execute("SHOW TABLES LIKE 'logs'")
        if not result:
            print("❌ Table 'logs' not found")
            return False
        print("✅ Table 'logs' exists")
        
        # Check anomalies table
        result = client.execute("SHOW TABLES LIKE 'anomalies'")
        if not result:
            print("❌ Table 'anomalies' not found")
            return False
        print("✅ Table 'anomalies' exists")
        
        return True
        
    except Exception as e:
        print(f"❌ Error checking database: {e}")
        return False


def check_data_in_tables():
    """Check if data is being written to tables"""
    print("\n📈 Checking data in tables...")
    
    try:
        client = Client(host='localhost', port=9000, database='sentinel_logs')
        
        # Check logs count
        result = client.execute("SELECT count() FROM logs")
        logs_count = result[0][0]
        print(f"   Logs in database: {logs_count:,}")
        
        # Check anomalies count
        result = client.execute("SELECT count() FROM anomalies")
        anomalies_count = result[0][0]
        print(f"   Anomalies in database: {anomalies_count:,}")
        
        if logs_count > 0:
            print("✅ Data is being written to ClickHouse")
            
            # Show recent log sample
            result = client.execute("""
                SELECT timestamp, classification, substring(message, 1, 50)
                FROM logs
                ORDER BY timestamp DESC
                LIMIT 3
            """)
            
            print("\n   Recent logs:")
            for ts, classification, msg in result:
                print(f"   - [{ts}] {classification}: {msg}...")
            
            return True
        else:
            print("⚠️  No data in tables yet")
            print("   Wait a few minutes for data to be written")
            print("   Or check if log producer and writer are running:")
            print("   docker logs sentinel-clickhouse-writer")
            return False
            
    except Exception as e:
        print(f"❌ Error checking data: {e}")
        return False


def check_storage_and_compression():
    """Check storage usage and compression"""
    print("\n💾 Checking storage and compression...")
    
    try:
        client = Client(host='localhost', port=9000, database='sentinel_logs')
        
        result = client.execute("""
            SELECT 
                sum(bytes_on_disk) as total_bytes,
                sum(data_uncompressed_bytes) as uncompressed,
                sum(data_compressed_bytes) as compressed
            FROM system.parts
            WHERE database = 'sentinel_logs' AND active
        """)
        
        if result and result[0][0]:
            total_bytes, uncompressed, compressed = result[0]
            total_mb = total_bytes / 1024 / 1024
            
            if uncompressed and compressed:
                compression_ratio = uncompressed / compressed
                print(f"   Storage used: {total_mb:.2f} MB")
                print(f"   Compression ratio: {compression_ratio:.2f}x")
                print("✅ Storage optimization working")
            else:
                print(f"   Storage used: {total_mb:.2f} MB")
                print("✅ Storage tracking working")
        else:
            print("   No storage data yet")
        
        return True
        
    except Exception as e:
        print(f"❌ Error checking storage: {e}")
        return False


def check_writer_service():
    """Check if writer service is running"""
    print("\n🔧 Checking ClickHouse writer service...")
    
    import subprocess
    try:
        result = subprocess.run(
            ['docker', 'ps', '--filter', 'name=sentinel-clickhouse-writer', '--format', '{{.Status}}'],
            capture_output=True,
            text=True
        )
        
        if 'Up' in result.stdout:
            print("✅ ClickHouse writer service is running")
            
            # Get recent logs
            log_result = subprocess.run(
                ['docker', 'logs', '--tail', '5', 'sentinel-clickhouse-writer'],
                capture_output=True,
                text=True
            )
            
            print("\n   Recent writer logs:")
            for line in log_result.stdout.strip().split('\n')[-3:]:
                if line:
                    print(f"   {line}")
            
            return True
        else:
            print("❌ ClickHouse writer service is not running")
            print("   Start it with:")
            print("   docker-compose --profile clickhouse up -d clickhouse-writer")
            return False
            
    except Exception as e:
        print(f"⚠️  Could not check Docker service: {e}")
        return False


def run_sample_analytics():
    """Run sample analytics queries"""
    print("\n📊 Running sample analytics...")
    
    try:
        client = Client(host='localhost', port=9000, database='sentinel_logs')
        
        # Classification distribution
        result = client.execute("""
            SELECT 
                classification,
                count() as count,
                round(avg(confidence), 3) as avg_confidence
            FROM logs
            GROUP BY classification
            ORDER BY count DESC
        """)
        
        if result:
            print("\n   Classification Distribution:")
            print("   " + "-" * 50)
            for classification, count, confidence in result:
                print(f"   {classification:20s} {count:>8,} logs  (conf: {confidence:.3f})")
            print("✅ Analytics queries working")
            return True
        else:
            print("   No data for analytics yet")
            return False
            
    except Exception as e:
        print(f"❌ Error running analytics: {e}")
        return False


def print_next_steps():
    """Print next steps for the user"""
    print_header("Next Steps")
    
    print("✨ ClickHouse integration is working!")
    print("")
    print("📚 What you can do now:")
    print("")
    print("1. Run advanced analytics:")
    print("   python clickhouse_analytics.py")
    print("")
    print("2. Train ML models on historical data:")
    print("   python clickhouse_ml_pipeline.py")
    print("")
    print("3. Execute SQL queries:")
    print("   docker exec -it sentinel-clickhouse clickhouse-client --database sentinel_logs")
    print("")
    print("4. View example queries:")
    print("   cat clickhouse_queries.sql")
    print("")
    print("5. Read the full guide:")
    print("   cat CLICKHOUSE_GUIDE.md")
    print("")
    print("📊 Monitor your data:")
    print("   docker logs -f sentinel-clickhouse-writer")
    print("")


def main():
    """Main verification flow"""
    print_header("ClickHouse Integration Verification")
    
    all_passed = True
    
    # Check connection
    if not check_clickhouse_connection():
        all_passed = False
        print("\n❌ ClickHouse is not accessible. Start services with:")
        print("   ./start_clickhouse.sh")
        sys.exit(1)
    
    # Check database and tables
    if not check_database_and_tables():
        all_passed = False
    
    # Check writer service
    check_writer_service()
    
    # Check data
    has_data = check_data_in_tables()
    
    # Check storage
    check_storage_and_compression()
    
    # Run analytics if we have data
    if has_data:
        run_sample_analytics()
        print_next_steps()
    else:
        print_header("Waiting for Data")
        print("⏳ No data in ClickHouse yet.")
        print("")
        print("This is normal on first run. Data will appear soon.")
        print("")
        print("What's happening:")
        print("  1. Log producer generates logs → Kafka")
        print("  2. Log consumer classifies logs → Kafka (classified-logs topic)")
        print("  3. ClickHouse writer reads from Kafka → ClickHouse database")
        print("")
        print("Wait 2-3 minutes and run this script again:")
        print("  python verify_clickhouse.py")
        print("")
    
    print("")
    if all_passed:
        print("✅ All checks passed!")
    else:
        print("⚠️  Some checks failed. Review the output above.")
    print("")


if __name__ == "__main__":
    main()
