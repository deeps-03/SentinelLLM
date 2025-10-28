#!/usr/bin/env python3
"""
Enhanced ClickHouse Writer Service for SentinelLLM
===================================================
Consumes logs from Kafka and writes them to ClickHouse.

NEW FEATURES:
- Writes raw logs to raw_logs table (MergeTree)
- Writes metrics to metrics table (SummingMergeTree)
- Supports new schema with classified_logs and anomalies
- Automatic batching and flushing
- Metrics tracking for observability
"""

import os
import json
import time
import logging
import hashlib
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
    os.getenv('RAW_LOGS_TOPIC', 'logs'),  # Raw logs from Loki
    os.getenv('CLASSIFIED_LOGS_TOPIC', 'classified-logs'),  # From old pipeline (optional)
    os.getenv('ANOMALIES_TOPIC', 'anomalies')
]
CLICKHOUSE_HOST = os.getenv('CLICKHOUSE_HOST', 'clickhouse')
CLICKHOUSE_PORT = int(os.getenv('CLICKHOUSE_PORT', '9000'))
CLICKHOUSE_USER = os.getenv('CLICKHOUSE_USER', 'default')
CLICKHOUSE_PASSWORD = os.getenv('CLICKHOUSE_PASSWORD', '')
CLICKHOUSE_DATABASE = os.getenv('CLICKHOUSE_DATABASE', 'default')
BATCH_SIZE = int(os.getenv('CLICKHOUSE_BATCH_SIZE', '1000'))
FLUSH_INTERVAL = int(os.getenv('CLICKHOUSE_FLUSH_INTERVAL', '10'))  # seconds

MAX_RETRIES = 20
RETRY_DELAY_SEC = 10


class ClickHouseWriter:
    """Enhanced writer for raw logs, classified logs, metrics, and anomalies"""
    
    def __init__(self):
        self.client = None
        self.consumer = None
        
        # Separate batches for each table
        self.batch_raw_logs = []
        self.batch_classified_logs = []
        self.batch_metrics = []
        self.batch_anomalies = []
        
        self.last_flush_time = time.time()
        
        # Statistics
        self.stats = {
            'raw_logs_written': 0,
            'classified_logs_written': 0,
            'metrics_written': 0,
            'anomalies_written': 0,
            'batches_written': 0,
            'errors': 0,
            'start_time': time.time()
        }
    
    def connect_clickhouse(self):
        """Connect to ClickHouse"""
        logger.info(f"Connecting to ClickHouse at {CLICKHOUSE_HOST}:{CLICKHOUSE_PORT}")
        
        for attempt in range(MAX_RETRIES):
            try:
                # Connect to ClickHouse
                self.client = Client(
                    host=CLICKHOUSE_HOST,
                    port=CLICKHOUSE_PORT,
                    database=CLICKHOUSE_DATABASE,
                    user=CLICKHOUSE_USER,
                    password=CLICKHOUSE_PASSWORD,
                    settings={'use_numpy': False}
                )
                
                # Test connection
                self.client.execute('SELECT 1')
                
                logger.info("✅ Successfully connected to ClickHouse")
                logger.info("ℹ️  Tables should be created using clickhouse_schema_improved.sql")
                return True
                
            except Exception as e:
                logger.warning(f"ClickHouse connection attempt {attempt + 1}/{MAX_RETRIES} failed: {e}")
                if attempt < MAX_RETRIES - 1:
                    logger.info(f"Retrying in {RETRY_DELAY_SEC} seconds...")
                    time.sleep(RETRY_DELAY_SEC)
        
        logger.error("❌ Failed to connect to ClickHouse after maximum retries")
        return False
    
    def connect_kafka(self):
        """Connect to Kafka as consumer"""
        logger.info(f"Connecting to Kafka at {KAFKA_BROKER}")
        logger.info(f"Subscribing to topics: {KAFKA_TOPICS}")
        
        for attempt in range(MAX_RETRIES):
            try:
                self.consumer = KafkaConsumer(
                    *KAFKA_TOPICS,
                    bootstrap_servers=[KAFKA_BROKER],
                    value_deserializer=lambda m: json.loads(m.decode('utf-8')),
                    auto_offset_reset='latest',
                    enable_auto_commit=True,
                    group_id='clickhouse-writer-group',
                    max_poll_records=BATCH_SIZE
                )
                
                logger.info("✅ Successfully connected to Kafka")
                return True
                
            except NoBrokersAvailable as e:
                logger.warning(f"Kafka connection attempt {attempt + 1}/{MAX_RETRIES} failed: {e}")
                if attempt < MAX_RETRIES - 1:
                    logger.info(f"Retrying in {RETRY_DELAY_SEC} seconds...")
                    time.sleep(RETRY_DELAY_SEC)
        
        logger.error("❌ Failed to connect to Kafka after maximum retries")
        return False
    
    def process_message(self, topic: str, message: Dict[str, Any]):
        """
        Process a Kafka message and add to appropriate batch.
        
        Args:
            topic: Kafka topic name
            message: Message payload
        """
        try:
            # Determine which table to write to based on topic
            if 'logs' in topic.lower() and 'classified' not in topic.lower():
                # Raw logs from Loki/producers
                self._add_raw_log(message)
            elif 'classified' in topic.lower():
                # Classified logs from old pipeline (optional)
                self._add_classified_log(message)
            elif 'anomalies' in topic.lower():
                # Anomalies
                self._add_anomaly(message)
            
            # Generate metrics from the message
            self._generate_metrics(message, topic)
            
        except Exception as e:
            logger.error(f"Error processing message from {topic}: {e}")
            self.stats['errors'] += 1
    
    def _add_raw_log(self, message: Dict[str, Any]):
        """Add raw log to batch."""
        try:
            # Extract fields
            timestamp = message.get('timestamp', datetime.now())
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            
            raw_log = {
                'timestamp': timestamp,
                'message': message.get('message', message.get('log', '')),
                'source': message.get('source', 'unknown'),
                'level': message.get('level', message.get('severity', 'INFO')),
                'service': message.get('service', message.get('app', 'unknown')),
                'host': message.get('host', message.get('hostname', 'unknown')),
                'metadata': json.dumps(message.get('metadata', {}))
            }
            
            self.batch_raw_logs.append(raw_log)
            
        except Exception as e:
            logger.error(f"Error adding raw log: {e}")
            self.stats['errors'] += 1
    
    def _add_classified_log(self, message: Dict[str, Any]):
        """Add classified log to batch (from old pipeline)."""
        try:
            timestamp = message.get('timestamp', datetime.now())
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            
            # Hash of raw log for deduplication
            raw_hash = hashlib.md5(
                f"{timestamp}{message.get('message', '')}".encode()
            ).hexdigest()
            
            classified_log = {
                'timestamp': timestamp,
                'raw_log_hash': raw_hash,
                'message': message.get('message', message.get('log', '')),
                'source': message.get('source', 'unknown'),
                'classification': message.get('classification', 'normal'),
                'confidence': float(message.get('confidence', 0.5)),
                'severity': message.get('severity', 'low'),
                'model_version': message.get('model_version', 'unknown'),
                'classified_at': datetime.now(),
                'suggestions': message.get('suggestions', ''),
                'root_cause': message.get('root_cause', ''),
                'recommended_action': message.get('recommended_action', ''),
                'features': {}  # Empty map
            }
            
            self.batch_classified_logs.append(classified_log)
            
        except Exception as e:
            logger.error(f"Error adding classified log: {e}")
            self.stats['errors'] += 1
    
    def _add_anomaly(self, message: Dict[str, Any]):
        """Add anomaly to batch."""
        try:
            timestamp = message.get('timestamp', datetime.now())
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            
            anomaly = {
                'timestamp': timestamp,
                'source': message.get('source', 'unknown'),
                'service': message.get('service', 'unknown'),
                'anomaly_type': message.get('anomaly_type', 'spike'),
                'anomaly_score': float(message.get('anomaly_score', 0.0)),
                'severity': message.get('severity', 'medium'),
                'baseline_value': float(message.get('baseline_value', 0.0)),
                'actual_value': float(message.get('actual_value', 0.0)),
                'deviation_percent': float(message.get('deviation_percent', 0.0)),
                'description': message.get('description', ''),
                'suggested_action': message.get('suggested_action', ''),
                'detector_version': message.get('detector_version', 'v1'),
                'detected_at': datetime.now()
            }
            
            self.batch_anomalies.append(anomaly)
            
        except Exception as e:
            logger.error(f"Error adding anomaly: {e}")
            self.stats['errors'] += 1
    
    def _generate_metrics(self, message: Dict[str, Any], topic: str):
        """
        Generate metrics from log messages.
        These will be auto-aggregated by SummingMergeTree.
        """
        try:
            timestamp = message.get('timestamp', datetime.now())
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            
            # Round to minute for aggregation
            timestamp = timestamp.replace(second=0, microsecond=0)
            
            source = message.get('source', 'unknown')
            service = message.get('service', message.get('app', 'unknown'))
            
            # Metric: Log count by level
            level = message.get('level', message.get('severity', 'INFO'))
            self.batch_metrics.append({
                'timestamp': timestamp,
                'metric_name': 'log_count',
                'source': source,
                'service': service,
                'value': 1.0,
                'tags': {'level': level}
            })
            
            # Metric: Incident count
            if message.get('classification') == 'incident':
                self.batch_metrics.append({
                    'timestamp': timestamp,
                    'metric_name': 'incident_count',
                    'source': source,
                    'service': service,
                    'value': 1.0,
                    'tags': {'severity': message.get('severity', 'unknown')}
                })
            
            # Metric: Anomaly count
            if 'anomaly' in topic.lower():
                self.batch_metrics.append({
                    'timestamp': timestamp,
                    'metric_name': 'anomaly_count',
                    'source': source,
                    'service': service,
                    'value': 1.0,
                    'tags': {
                        'type': message.get('anomaly_type', 'unknown'),
                        'severity': message.get('severity', 'unknown')
                    }
                })
            
        except Exception as e:
            logger.error(f"Error generating metrics: {e}")
    
    def flush_batches(self, force: bool = False):
        """
        Flush all batches to ClickHouse.
        
        Args:
            force: Force flush regardless of batch size
        """
        current_time = time.time()
        time_since_flush = current_time - self.last_flush_time
        
        # Check if we should flush
        total_batch_size = (
            len(self.batch_raw_logs) +
            len(self.batch_classified_logs) +
            len(self.batch_metrics) +
            len(self.batch_anomalies)
        )
        
        should_flush = (
            force or
            total_batch_size >= BATCH_SIZE or
            time_since_flush >= FLUSH_INTERVAL
        )
        
        if not should_flush:
            return
        
        try:
            # Flush raw logs
            if self.batch_raw_logs:
                self.client.execute(
                    """
                    INSERT INTO raw_logs (
                        timestamp, message, source, level, service, host, metadata
                    ) VALUES
                    """,
                    self.batch_raw_logs
                )
                self.stats['raw_logs_written'] += len(self.batch_raw_logs)
                logger.info(f"✅ Wrote {len(self.batch_raw_logs)} raw logs to ClickHouse")
                self.batch_raw_logs = []
            
            # Flush classified logs
            if self.batch_classified_logs:
                self.client.execute(
                    """
                    INSERT INTO classified_logs (
                        timestamp, raw_log_hash, message, source,
                        classification, confidence, severity,
                        model_version, classified_at,
                        suggestions, root_cause, recommended_action, features
                    ) VALUES
                    """,
                    self.batch_classified_logs
                )
                self.stats['classified_logs_written'] += len(self.batch_classified_logs)
                logger.info(f"✅ Wrote {len(self.batch_classified_logs)} classified logs to ClickHouse")
                self.batch_classified_logs = []
            
            # Flush metrics
            if self.batch_metrics:
                self.client.execute(
                    """
                    INSERT INTO metrics (
                        timestamp, metric_name, source, service, value, tags
                    ) VALUES
                    """,
                    self.batch_metrics
                )
                self.stats['metrics_written'] += len(self.batch_metrics)
                logger.info(f"✅ Wrote {len(self.batch_metrics)} metrics to ClickHouse")
                self.batch_metrics = []
            
            # Flush anomalies
            if self.batch_anomalies:
                self.client.execute(
                    """
                    INSERT INTO anomalies (
                        timestamp, source, service,
                        anomaly_type, anomaly_score, severity,
                        baseline_value, actual_value, deviation_percent,
                        description, suggested_action,
                        detector_version, detected_at
                    ) VALUES
                    """,
                    self.batch_anomalies
                )
                self.stats['anomalies_written'] += len(self.batch_anomalies)
                logger.info(f"✅ Wrote {len(self.batch_anomalies)} anomalies to ClickHouse")
                self.batch_anomalies = []
            
            self.stats['batches_written'] += 1
            self.last_flush_time = current_time
            
        except Exception as e:
            logger.error(f"Error flushing batches: {e}")
            self.stats['errors'] += 1
    
    def log_stats(self):
        """Log statistics."""
        uptime = time.time() - self.stats['start_time']
        logger.info(f"📊 Statistics (uptime: {uptime:.0f}s):")
        logger.info(f"   Raw logs written: {self.stats['raw_logs_written']}")
        logger.info(f"   Classified logs written: {self.stats['classified_logs_written']}")
        logger.info(f"   Metrics written: {self.stats['metrics_written']}")
        logger.info(f"   Anomalies written: {self.stats['anomalies_written']}")
        logger.info(f"   Batches written: {self.stats['batches_written']}")
        logger.info(f"   Errors: {self.stats['errors']}")
    
    def run(self):
        """Main processing loop."""
        logger.info("🚀 Starting ClickHouse Writer Service...")
        
        # Connect to services
        if not self.connect_clickhouse():
            logger.error("Failed to connect to ClickHouse. Exiting.")
            return
        
        if not self.connect_kafka():
            logger.error("Failed to connect to Kafka. Exiting.")
            return
        
        logger.info("✅ All connections established. Starting message processing...")
        
        last_stats_time = time.time()
        
        try:
            for message in self.consumer:
                # Process message
                self.process_message(message.topic, message.value)
                
                # Flush batches if needed
                self.flush_batches()
                
                # Log stats every 60 seconds
                if time.time() - last_stats_time >= 60:
                    self.log_stats()
                    last_stats_time = time.time()
                    
        except KeyboardInterrupt:
            logger.info("⚠️  Received shutdown signal. Flushing remaining batches...")
            self.flush_batches(force=True)
            self.log_stats()
            logger.info("👋 Shutdown complete")
        except Exception as e:
            logger.error(f"Fatal error: {e}", exc_info=True)
            self.flush_batches(force=True)


def main():
    """Main entry point."""
    writer = ClickHouseWriter()
    writer.run()


if __name__ == '__main__':
    main()
