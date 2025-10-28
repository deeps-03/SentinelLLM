#!/usr/bin/env python3
"""
ClickHouse Log Writer Service
Consumes classified logs from Kafka and writes them to ClickHouse for long-term storage and analytics
"""

import os
import json
import time
import logging
from datetime import datetime
from typing import List, Dict, Any
from kafka import KafkaConsumer
from kafka.errors import NoBrokersAvailable
from clickhouse_driver import Client
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Configuration
KAFKA_BROKER = os.getenv('KAFKA_BROKER', 'kafka:9093')
KAFKA_TOPICS = [
    os.getenv('CLASSIFIED_LOGS_TOPIC', 'classified-logs'),
    os.getenv('ANOMALIES_TOPIC', 'anomalies')
]
CLICKHOUSE_HOST = os.getenv('CLICKHOUSE_HOST', 'clickhouse')
CLICKHOUSE_PORT = int(os.getenv('CLICKHOUSE_PORT', '9000'))
CLICKHOUSE_USER = os.getenv('CLICKHOUSE_USER', 'default')
CLICKHOUSE_PASSWORD = os.getenv('CLICKHOUSE_PASSWORD', '')
CLICKHOUSE_DATABASE = os.getenv('CLICKHOUSE_DATABASE', 'sentinel_logs')
BATCH_SIZE = int(os.getenv('CLICKHOUSE_BATCH_SIZE', '1000'))
FLUSH_INTERVAL = int(os.getenv('CLICKHOUSE_FLUSH_INTERVAL', '10'))  # seconds

MAX_RETRIES = 20
RETRY_DELAY_SEC = 10


class ClickHouseWriter:
    """Writes logs from Kafka to ClickHouse database"""
    
    def __init__(self):
        self.client = None
        self.consumer = None
        self.batch_logs = []
        self.batch_anomalies = []
        self.last_flush_time = time.time()
        
        # Statistics
        self.stats = {
            'logs_written': 0,
            'anomalies_written': 0,
            'batches_written': 0,
            'errors': 0,
            'start_time': time.time()
        }
    
    def connect_clickhouse(self):
        """Connect to ClickHouse and create database/tables"""
        logger.info(f"Connecting to ClickHouse at {CLICKHOUSE_HOST}:{CLICKHOUSE_PORT}")
        
        for attempt in range(MAX_RETRIES):
            try:
                # Connect to ClickHouse
                self.client = Client(
                    host=CLICKHOUSE_HOST,
                    port=CLICKHOUSE_PORT,
                    user=CLICKHOUSE_USER,
                    password=CLICKHOUSE_PASSWORD,
                    settings={'use_numpy': False}
                )
                
                # Create database if not exists
                self.client.execute(f'CREATE DATABASE IF NOT EXISTS {CLICKHOUSE_DATABASE}')
                
                # Reconnect to the specific database
                self.client = Client(
                    host=CLICKHOUSE_HOST,
                    port=CLICKHOUSE_PORT,
                    database=CLICKHOUSE_DATABASE,
                    user=CLICKHOUSE_USER,
                    password=CLICKHOUSE_PASSWORD,
                    settings={'use_numpy': False}
                )
                
                # Create tables
                self._create_tables()
                
                logger.info("✅ Successfully connected to ClickHouse and created tables")
                return True
                
            except Exception as e:
                logger.warning(f"ClickHouse connection attempt {attempt + 1}/{MAX_RETRIES} failed: {e}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY_SEC)
                else:
                    logger.error("Failed to connect to ClickHouse after all retries")
                    raise
        
        return False
    
    def _create_tables(self):
        """Create ClickHouse tables with optimized schema"""
        
        # Main logs table
        logs_table = f'''
        CREATE TABLE IF NOT EXISTS {CLICKHOUSE_DATABASE}.logs (
            timestamp DateTime64(3),
            message String,
            classification LowCardinality(String),
            source LowCardinality(String),
            level LowCardinality(String),
            suggestions String,
            confidence Float32,
            source_topic LowCardinality(String),
            classified_timestamp DateTime64(3),
            metadata String
        ) ENGINE = MergeTree()
        PARTITION BY toYYYYMM(timestamp)
        ORDER BY (timestamp, classification, source)
        TTL timestamp + INTERVAL 1 YEAR
        SETTINGS index_granularity = 8192
        '''
        
        # Anomalies table
        anomalies_table = f'''
        CREATE TABLE IF NOT EXISTS {CLICKHOUSE_DATABASE}.anomalies (
            timestamp DateTime64(3),
            anomaly_type LowCardinality(String),
            message String,
            score Float32,
            severity LowCardinality(String),
            source LowCardinality(String),
            details String,
            metrics String
        ) ENGINE = MergeTree()
        PARTITION BY toYYYYMM(timestamp)
        ORDER BY (timestamp, anomaly_type, severity)
        TTL timestamp + INTERVAL 1 YEAR
        SETTINGS index_granularity = 8192
        '''
        
        # Materialized view for hourly aggregations
        hourly_stats_view = f'''
        CREATE MATERIALIZED VIEW IF NOT EXISTS {CLICKHOUSE_DATABASE}.logs_hourly_stats
        ENGINE = SummingMergeTree()
        PARTITION BY toYYYYMM(hour)
        ORDER BY (hour, classification, source)
        AS SELECT
            toStartOfHour(timestamp) as hour,
            classification,
            source,
            count() as log_count,
            avg(confidence) as avg_confidence
        FROM {CLICKHOUSE_DATABASE}.logs
        GROUP BY hour, classification, source
        '''
        
        # Execute table creation
        self.client.execute(logs_table)
        logger.info("✅ Created/verified logs table")
        
        self.client.execute(anomalies_table)
        logger.info("✅ Created/verified anomalies table")
        
        try:
            self.client.execute(hourly_stats_view)
            logger.info("✅ Created/verified hourly stats materialized view")
        except Exception as e:
            logger.warning(f"Materialized view might already exist: {e}")
    
    def connect_kafka(self):
        """Connect to Kafka consumer"""
        logger.info(f"Connecting to Kafka at {KAFKA_BROKER}")
        
        for attempt in range(MAX_RETRIES):
            try:
                self.consumer = KafkaConsumer(
                    *KAFKA_TOPICS,
                    bootstrap_servers=[KAFKA_BROKER],
                    auto_offset_reset='earliest',
                    enable_auto_commit=True,
                    group_id='clickhouse-writer',
                    value_deserializer=lambda x: json.loads(x.decode('utf-8')),
                    max_poll_records=500,
                    session_timeout_ms=30000,
                    request_timeout_ms=60000
                )
                
                logger.info(f"✅ Successfully connected to Kafka topics: {KAFKA_TOPICS}")
                return True
                
            except NoBrokersAvailable:
                logger.warning(f"Kafka connection attempt {attempt + 1}/{MAX_RETRIES} failed")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY_SEC)
                else:
                    logger.error("Failed to connect to Kafka after all retries")
                    raise
        
        return False
    
    def process_log_entry(self, log_data: Dict[str, Any], topic: str):
        """Process a single log entry and add to batch"""
        
        if 'anomalies' in topic.lower():
            # Process anomaly entry
            anomaly = (
                datetime.fromtimestamp(log_data.get('timestamp', time.time())),
                log_data.get('type', 'general'),
                log_data.get('message', ''),
                float(log_data.get('score', 0.0)),
                log_data.get('severity', 'medium'),
                log_data.get('source', 'unknown'),
                json.dumps(log_data.get('details', {})),
                json.dumps(log_data.get('metrics', {}))
            )
            self.batch_anomalies.append(anomaly)
            
        else:
            # Process classified log entry
            timestamp = log_data.get('timestamp')
            if isinstance(timestamp, (int, float)):
                timestamp = datetime.fromtimestamp(timestamp)
            elif isinstance(timestamp, str):
                try:
                    timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                except:
                    timestamp = datetime.now()
            else:
                timestamp = datetime.now()
            
            classified_timestamp = log_data.get('classified_timestamp')
            if isinstance(classified_timestamp, (int, float)):
                classified_timestamp = datetime.fromtimestamp(classified_timestamp)
            else:
                classified_timestamp = timestamp
            
            log = (
                timestamp,
                log_data.get('message', ''),
                log_data.get('classification', 'normal'),
                log_data.get('source', 'unknown'),
                log_data.get('level', 'info'),
                log_data.get('suggestions', ''),
                float(log_data.get('confidence', 0.0)),
                log_data.get('source_topic', topic),
                classified_timestamp,
                json.dumps({k: v for k, v in log_data.items() 
                           if k not in ['timestamp', 'message', 'classification', 
                                      'source', 'level', 'suggestions', 'confidence']})
            )
            self.batch_logs.append(log)
    
    def flush_batches(self, force=False):
        """Write batched data to ClickHouse"""
        current_time = time.time()
        should_flush = (
            force or
            len(self.batch_logs) >= BATCH_SIZE or
            len(self.batch_anomalies) >= BATCH_SIZE or
            (current_time - self.last_flush_time) >= FLUSH_INTERVAL
        )
        
        if not should_flush:
            return
        
        try:
            # Insert logs
            if self.batch_logs:
                self.client.execute(
                    f'INSERT INTO {CLICKHOUSE_DATABASE}.logs VALUES',
                    self.batch_logs
                )
                count = len(self.batch_logs)
                self.stats['logs_written'] += count
                self.stats['batches_written'] += 1
                logger.info(f"✅ Wrote {count} logs to ClickHouse (total: {self.stats['logs_written']})")
                self.batch_logs = []
            
            # Insert anomalies
            if self.batch_anomalies:
                self.client.execute(
                    f'INSERT INTO {CLICKHOUSE_DATABASE}.anomalies VALUES',
                    self.batch_anomalies
                )
                count = len(self.batch_anomalies)
                self.stats['anomalies_written'] += count
                logger.info(f"✅ Wrote {count} anomalies to ClickHouse (total: {self.stats['anomalies_written']})")
                self.batch_anomalies = []
            
            self.last_flush_time = current_time
            
        except Exception as e:
            logger.error(f"Error writing to ClickHouse: {e}")
            self.stats['errors'] += 1
            # Don't clear batches on error - will retry on next flush
    
    def log_statistics(self):
        """Log current statistics"""
        uptime = time.time() - self.stats['start_time']
        rate = self.stats['logs_written'] / uptime if uptime > 0 else 0
        
        logger.info(f"📊 Statistics - Logs: {self.stats['logs_written']}, "
                   f"Anomalies: {self.stats['anomalies_written']}, "
                   f"Batches: {self.stats['batches_written']}, "
                   f"Errors: {self.stats['errors']}, "
                   f"Rate: {rate:.1f} logs/sec")
    
    def run(self):
        """Main run loop"""
        logger.info("🚀 Starting ClickHouse Writer Service...")
        
        # Connect to services
        self.connect_clickhouse()
        self.connect_kafka()
        
        logger.info("✅ ClickHouse Writer Service initialized successfully")
        logger.info(f"📝 Consuming from topics: {KAFKA_TOPICS}")
        logger.info(f"💾 Writing to database: {CLICKHOUSE_DATABASE}")
        logger.info(f"📦 Batch size: {BATCH_SIZE}, Flush interval: {FLUSH_INTERVAL}s")
        
        message_count = 0
        last_stats_time = time.time()
        
        try:
            for message in self.consumer:
                try:
                    # Process the log entry
                    self.process_log_entry(message.value, message.topic)
                    message_count += 1
                    
                    # Flush batches if needed
                    self.flush_batches()
                    
                    # Log statistics every 100 messages
                    if message_count % 100 == 0:
                        current_time = time.time()
                        if current_time - last_stats_time >= 30:  # Every 30 seconds
                            self.log_statistics()
                            last_stats_time = current_time
                    
                except Exception as e:
                    logger.error(f"Error processing message: {e}")
                    self.stats['errors'] += 1
                    continue
        
        except KeyboardInterrupt:
            logger.info("\n🛑 Received interrupt signal, shutting down...")
        
        finally:
            # Flush remaining batches
            logger.info("Flushing remaining batches...")
            self.flush_batches(force=True)
            
            # Log final statistics
            self.log_statistics()
            
            # Close connections
            if self.consumer:
                self.consumer.close()
            
            logger.info("✅ ClickHouse Writer Service stopped")


def main():
    """Main entry point"""
    writer = ClickHouseWriter()
    writer.run()


if __name__ == "__main__":
    main()
