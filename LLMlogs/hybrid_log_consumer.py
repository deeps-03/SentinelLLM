"""
Hybrid Log Consumer - Dual-Write Architecture
==============================================
Consumes from Kafka and writes to BOTH:
1. VictoriaMetrics (real-time visualization)
2. ClickHouse (historical analysis + ML training)

This maintains real-time performance while building historical dataset.
"""

import os
import json
import time
from datetime import datetime
from typing import Dict, List, Any, Optional
from confluent_kafka import Consumer, KafkaError
from clickhouse_driver import Client as ClickHouseClient
import requests
from collections import defaultdict

class HybridLogConsumer:
    """
    Dual-write consumer for hybrid architecture.
    Writes to both VictoriaMetrics and ClickHouse.
    """
    
    def __init__(self):
        # Kafka configuration
        self.kafka_config = {
            'bootstrap.servers': os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'kafka:9092'),
            'group.id': 'hybrid-log-consumer',
            'auto.offset.reset': 'earliest',
            'enable.auto.commit': True
        }
        
        # ClickHouse configuration
        self.clickhouse_host = os.getenv('CLICKHOUSE_HOST', 'clickhouse')
        self.clickhouse_port = int(os.getenv('CLICKHOUSE_PORT', '9000'))
        self.clickhouse_db = os.getenv('CLICKHOUSE_DB', 'sentinellm')
        self.clickhouse_user = os.getenv('CLICKHOUSE_USER', 'default')
        self.clickhouse_password = os.getenv('CLICKHOUSE_PASSWORD', 'sentinel_admin_2025')
        
        # VictoriaMetrics configuration
        self.victoria_url = os.getenv('VICTORIA_METRICS_URL', 'http://victoria-metrics:8428')
        self.victoria_write_url = f"{self.victoria_url}/api/v1/import/prometheus"
        
        # Kafka topics to consume
        self.topics = [
            'logs',  # Raw logs from producer
            'classified-logs',  # AI-classified logs
            'anomalies'  # Detected anomalies
        ]
        
        # Initialize connections
        self.consumer = None
        self.clickhouse_client = None
        
        # Batching configuration
        self.batch_size = 1000
        self.batch_timeout = 5  # seconds
        self.clickhouse_batch = []
        self.last_flush = time.time()
        
        # Metrics
        self.metrics = defaultdict(int)
        
    def connect(self):
        """Initialize connections to Kafka, ClickHouse, and VictoriaMetrics."""
        # Connect to Kafka
        self.consumer = Consumer(self.kafka_config)
        self.consumer.subscribe(self.topics)
        print(f"✅ Connected to Kafka topics: {self.topics}")
        
        # Connect to ClickHouse
        try:
            self.clickhouse_client = ClickHouseClient(
                host=self.clickhouse_host,
                port=self.clickhouse_port,
                database=self.clickhouse_db,
                user=self.clickhouse_user,
                password=self.clickhouse_password
            )
            # Test connection
            self.clickhouse_client.execute('SELECT 1')
            print(f"✅ Connected to ClickHouse at {self.clickhouse_host}:{self.clickhouse_port}")
        except Exception as e:
            print(f"❌ Failed to connect to ClickHouse: {e}")
            self.clickhouse_client = None
        
        # Test VictoriaMetrics
        try:
            response = requests.get(f"{self.victoria_url}/health", timeout=5)
            if response.status_code == 200:
                print(f"✅ VictoriaMetrics is healthy at {self.victoria_url}")
        except Exception as e:
            print(f"⚠️  VictoriaMetrics connection test failed: {e}")
    
    def write_to_clickhouse(self, table: str, data: List[tuple]):
        """Write batch data to ClickHouse."""
        if not self.clickhouse_client or not data:
            return
        
        try:
            if table == 'raw_logs':
                query = """
                INSERT INTO sentinellm.raw_logs 
                (timestamp, log_id, message, source, level, service, host, environment, labels, raw_data)
                VALUES
                """
            elif table == 'classified_logs':
                query = """
                INSERT INTO sentinellm.classified_logs
                (timestamp, log_id, message, source, classification, confidence, model_version, 
                 is_anomaly, anomaly_score, severity, category, subcategory, features)
                VALUES
                """
            elif table == 'anomalies':
                query = """
                INSERT INTO sentinellm.anomalies
                (timestamp, log_id, message, source, anomaly_type, anomaly_score, severity, context, related_logs)
                VALUES
                """
            elif table == 'metrics_historical':
                query = """
                INSERT INTO sentinellm.metrics_historical
                (timestamp, metric_name, metric_value, source, service, labels)
                VALUES
                """
            
            self.clickhouse_client.execute(query, data)
            self.metrics['clickhouse_writes'] += len(data)
            print(f"📊 Wrote {len(data)} records to ClickHouse table: {table}")
        
        except Exception as e:
            print(f"❌ ClickHouse write error for table {table}: {e}")
            self.metrics['clickhouse_errors'] += 1
    
    def write_to_victoria_metrics(self, metric_name: str, value: float, labels: Dict[str, str]):
        """Write metrics to VictoriaMetrics in Prometheus format."""
        try:
            # Convert to Prometheus exposition format
            label_str = ','.join([f'{k}="{v}"' for k, v in labels.items()])
            prometheus_line = f"{metric_name}{{{label_str}}} {value} {int(time.time() * 1000)}\n"
            
            response = requests.post(
                self.victoria_write_url,
                data=prometheus_line,
                headers={'Content-Type': 'text/plain'},
                timeout=5
            )
            
            if response.status_code == 204:
                self.metrics['victoria_writes'] += 1
            else:
                print(f"⚠️  VictoriaMetrics returned status {response.status_code}")
                self.metrics['victoria_errors'] += 1
        
        except Exception as e:
            print(f"❌ VictoriaMetrics write error: {e}")
            self.metrics['victoria_errors'] += 1
    
    def process_classified_log(self, log_data: Dict[str, Any]):
        """
        Process a classified log and write to both systems.
        - ClickHouse: Full log with all details
        - VictoriaMetrics: Metrics derived from log
        """
        try:
            # Handle both Unix timestamp (float) and ISO format string
            timestamp_value = log_data.get('timestamp', datetime.now().timestamp())
            if isinstance(timestamp_value, (int, float)):
                timestamp = datetime.fromtimestamp(timestamp_value)
            else:
                timestamp = datetime.fromisoformat(timestamp_value)
            
            log_id = log_data.get('log_id', '')
            message = log_data.get('message', '')
            source = log_data.get('source', 'unknown')
            classification = log_data.get('classification', 'unknown')
            confidence = float(log_data.get('confidence', 0.0))
            model_version = log_data.get('model_version', 'v1')
            is_anomaly = 1 if log_data.get('is_anomaly', False) else 0
            anomaly_score = float(log_data.get('anomaly_score', 0.0))
            severity = log_data.get('severity', 'info')
            category = log_data.get('category', '')
            subcategory = log_data.get('subcategory', '')
            features = log_data.get('features', {})
            
            # 1. Write to ClickHouse (batched)
            clickhouse_row = (
                timestamp,
                log_id,
                message,
                source,
                classification,
                confidence,
                model_version,
                is_anomaly,
                anomaly_score,
                severity,
                category,
                subcategory,
                features
            )
            self.clickhouse_batch.append(('classified_logs', clickhouse_row))
            
            # 2. Write to VictoriaMetrics (real-time metrics)
            labels = {
                'source': source,
                'classification': classification,
                'severity': severity,
                'model_version': model_version
            }
            
            # Counter: total logs
            self.write_to_victoria_metrics('log_classified_total', 1, labels)
            
            # Gauge: confidence score
            self.write_to_victoria_metrics('log_classification_confidence', confidence, labels)
            
            # Counter: anomalies
            if is_anomaly:
                self.write_to_victoria_metrics('log_anomaly_detected_total', 1, labels)
                self.write_to_victoria_metrics('log_anomaly_score', anomaly_score, labels)
            
            # Counter by severity
            if severity in ['critical', 'error', 'warning']:
                self.write_to_victoria_metrics(f'log_{severity}_total', 1, labels)
            
            self.metrics['classified_logs_processed'] += 1
        
        except Exception as e:
            print(f"❌ Error processing classified log: {e}")
            self.metrics['processing_errors'] += 1
    
    def process_raw_log(self, log_data: Dict[str, Any]):
        """Process raw log and store in ClickHouse for ML training."""
        try:
            # Handle both Unix timestamp (float) and ISO format string
            timestamp_value = log_data.get('timestamp', datetime.now().timestamp())
            if isinstance(timestamp_value, (int, float)):
                # Convert Unix timestamp to datetime
                timestamp = datetime.fromtimestamp(timestamp_value)
            else:
                # Parse ISO format string
                timestamp = datetime.fromisoformat(timestamp_value)
            
            log_id = log_data.get('log_id', '')
            message = log_data.get('message', '')
            source = log_data.get('source', 'unknown')
            level = log_data.get('level', 'info')
            service = log_data.get('service', 'unknown')
            host = log_data.get('host', 'unknown')
            environment = log_data.get('environment', 'production')
            labels = log_data.get('labels', {})
            raw_data = json.dumps(log_data)
            
            clickhouse_row = (
                timestamp,
                log_id,
                message,
                source,
                level,
                service,
                host,
                environment,
                labels,
                raw_data
            )
            self.clickhouse_batch.append(('raw_logs', clickhouse_row))
            self.metrics['raw_logs_processed'] += 1
        
        except Exception as e:
            print(f"❌ Error processing raw log: {e}")
            self.metrics['processing_errors'] += 1
    
    def process_anomaly(self, anomaly_data: Dict[str, Any]):
        """Process anomaly detection and write to both systems."""
        try:
            # Handle both Unix timestamp (float) and ISO format string
            timestamp_value = anomaly_data.get('timestamp', datetime.now().timestamp())
            if isinstance(timestamp_value, (int, float)):
                timestamp = datetime.fromtimestamp(timestamp_value)
            else:
                timestamp = datetime.fromisoformat(timestamp_value)
            log_id = anomaly_data.get('log_id', '')
            message = anomaly_data.get('message', '')
            source = anomaly_data.get('source', 'unknown')
            anomaly_type = anomaly_data.get('anomaly_type', 'unknown')
            anomaly_score = float(anomaly_data.get('anomaly_score', 0.0))
            severity = anomaly_data.get('severity', 'warning')
            context = anomaly_data.get('context', '')
            related_logs = anomaly_data.get('related_logs', [])
            
            # Write to ClickHouse
            clickhouse_row = (
                timestamp,
                log_id,
                message,
                source,
                anomaly_type,
                anomaly_score,
                severity,
                context,
                related_logs
            )
            self.clickhouse_batch.append(('anomalies', clickhouse_row))
            
            # Write to VictoriaMetrics
            labels = {
                'source': source,
                'anomaly_type': anomaly_type,
                'severity': severity
            }
            self.write_to_victoria_metrics('anomaly_detected_total', 1, labels)
            self.write_to_victoria_metrics('anomaly_score', anomaly_score, labels)
            
            self.metrics['anomalies_processed'] += 1
        
        except Exception as e:
            print(f"❌ Error processing anomaly: {e}")
            self.metrics['processing_errors'] += 1
    
    def flush_clickhouse_batch(self):
        """Flush batched data to ClickHouse."""
        if not self.clickhouse_batch:
            return
        
        # Group by table
        tables = defaultdict(list)
        for table, row in self.clickhouse_batch:
            tables[table].append(row)
        
        # Write each table's batch
        for table, rows in tables.items():
            self.write_to_clickhouse(table, rows)
        
        self.clickhouse_batch = []
        self.last_flush = time.time()
    
    def run(self):
        """Main consumer loop."""
        print("🚀 Starting Hybrid Log Consumer (Dual-Write Mode)")
        print(f"   - Writing to ClickHouse: {self.clickhouse_host}")
        print(f"   - Writing to VictoriaMetrics: {self.victoria_url}")
        print(f"   - Consuming from topics: {self.topics}")
        print()
        
        self.connect()
        
        try:
            while True:
                msg = self.consumer.poll(timeout=1.0)
                
                if msg is None:
                    # Check if we should flush batch
                    if time.time() - self.last_flush >= self.batch_timeout:
                        self.flush_clickhouse_batch()
                    continue
                
                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    else:
                        print(f"❌ Kafka error: {msg.error()}")
                        continue
                
                # Parse message
                try:
                    data = json.loads(msg.value().decode('utf-8'))
                    topic = msg.topic()
                    
                    # Route to appropriate handler
                    if topic == 'classified-logs':
                        self.process_classified_log(data)
                    elif topic == 'logs' or topic == 'raw-logs':
                        self.process_raw_log(data)
                    elif topic == 'anomalies':
                        self.process_anomaly(data)
                    
                    # Flush batch if needed
                    if len(self.clickhouse_batch) >= self.batch_size:
                        self.flush_clickhouse_batch()
                
                except json.JSONDecodeError as e:
                    print(f"❌ JSON decode error: {e}")
                    self.metrics['json_errors'] += 1
                except Exception as e:
                    print(f"❌ Processing error: {e}")
                    self.metrics['processing_errors'] += 1
                
                # Print metrics every 1000 messages
                total = sum([v for k, v in self.metrics.items() if 'processed' in k])
                if total > 0 and total % 1000 == 0:
                    self.print_metrics()
        
        except KeyboardInterrupt:
            print("\n⚠️  Shutting down...")
        
        finally:
            # Flush remaining batch
            self.flush_clickhouse_batch()
            self.consumer.close()
            if self.clickhouse_client:
                self.clickhouse_client.disconnect()
            self.print_metrics()
    
    def print_metrics(self):
        """Print current metrics."""
        print("\n" + "="*60)
        print("📊 HYBRID CONSUMER METRICS")
        print("="*60)
        print(f"Classified Logs Processed: {self.metrics['classified_logs_processed']}")
        print(f"Raw Logs Processed: {self.metrics['raw_logs_processed']}")
        print(f"Anomalies Processed: {self.metrics['anomalies_processed']}")
        print(f"ClickHouse Writes: {self.metrics['clickhouse_writes']}")
        print(f"VictoriaMetrics Writes: {self.metrics['victoria_writes']}")
        print(f"ClickHouse Errors: {self.metrics['clickhouse_errors']}")
        print(f"VictoriaMetrics Errors: {self.metrics['victoria_errors']}")
        print(f"Processing Errors: {self.metrics['processing_errors']}")
        print("="*60 + "\n")

if __name__ == "__main__":
    consumer = HybridLogConsumer()
    consumer.run()
