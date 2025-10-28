#!/usr/bin/env python3
"""
Lightweight Classifier Agent for SentinelLLM
=============================================
This agent polls ClickHouse for new raw logs, classifies them using a 
lightweight ML model, and writes predictions back to ClickHouse.

Benefits:
- Decouples heavy ML from real-time ingestion pipeline
- Can batch process 10,000s of logs efficiently
- Can retrain and reclassify historical data
- Simple to deploy and monitor

Usage:
    python lightweight_classifier.py --batch-size 5000 --interval 10
"""

import os
import sys
import time
import hashlib
import logging
import argparse
from datetime import datetime
from typing import List, Dict, Any
import json

import numpy as np
from clickhouse_driver import Client
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
import joblib

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class LightweightClassifier:
    """
    Lightweight classifier that polls ClickHouse and classifies logs.
    
    Architecture:
    1. Poll raw_logs for unprocessed logs
    2. Batch classify using lightweight ML model
    3. Insert predictions into classified_logs
    4. Track watermark for incremental processing
    """
    
    def __init__(
        self,
        clickhouse_host: str = 'localhost',
        clickhouse_port: int = 9000,
        model_path: str = None,
        vectorizer_path: str = None,
        batch_size: int = 5000,
        poll_interval: int = 10
    ):
        """
        Initialize the classifier agent.
        
        Args:
            clickhouse_host: ClickHouse server host
            clickhouse_port: ClickHouse server port
            model_path: Path to pre-trained model (joblib)
            vectorizer_path: Path to pre-trained vectorizer (joblib)
            batch_size: Number of logs to process per batch
            poll_interval: Seconds between polling
        """
        self.clickhouse_host = clickhouse_host
        self.clickhouse_port = clickhouse_port
        self.batch_size = batch_size
        self.poll_interval = poll_interval
        
        # Initialize ClickHouse client
        self.client = Client(
            host=clickhouse_host,
            port=clickhouse_port,
            database='default'
        )
        logger.info(f"Connected to ClickHouse at {clickhouse_host}:{clickhouse_port}")
        
        # Load or train model
        self.model_path = model_path or 'models/classifier.joblib'
        self.vectorizer_path = vectorizer_path or 'models/vectorizer.joblib'
        self.load_or_train_model()
        
        # Watermark tracking (last processed timestamp)
        self.watermark = self.get_last_watermark()
        logger.info(f"Starting from watermark: {self.watermark}")
    
    def load_or_train_model(self):
        """Load pre-trained model or train a new one."""
        try:
            # Try to load existing model
            self.model = joblib.load(self.model_path)
            self.vectorizer = joblib.load(self.vectorizer_path)
            logger.info(f"Loaded model from {self.model_path}")
        except FileNotFoundError:
            logger.warning("No pre-trained model found. Training new model...")
            self.train_initial_model()
    
    def train_initial_model(self):
        """
        Train an initial model using rule-based labels.
        This is a bootstrap model - it will be retrained later with better data.
        """
        logger.info("Training initial rule-based model...")
        
        # Sample training data (rule-based labels)
        training_data = [
            ("ERROR: Connection refused", "incident"),
            ("CRITICAL: Out of memory", "incident"),
            ("WARN: High latency detected", "preventive_action"),
            ("INFO: Request completed", "normal"),
            ("DEBUG: Processing request", "normal"),
            ("ERROR: Database timeout", "incident"),
            ("WARN: Disk usage at 85%", "preventive_action"),
            ("ERROR: Failed to authenticate", "incident"),
            ("INFO: User logged in", "normal"),
            ("CRITICAL: Service unavailable", "incident"),
            ("WARN: Slow query detected", "preventive_action"),
            ("ERROR: File not found", "incident"),
            ("INFO: Cache hit", "normal"),
            ("WARN: Certificate expiring soon", "preventive_action"),
            ("ERROR: Network unreachable", "incident"),
        ]
        
        messages = [msg for msg, _ in training_data]
        labels = [label for _, label in training_data]
        
        # Train vectorizer
        self.vectorizer = TfidfVectorizer(
            max_features=1000,
            ngram_range=(1, 2),
            min_df=1
        )
        X = self.vectorizer.fit_transform(messages)
        
        # Train classifier
        self.model = RandomForestClassifier(
            n_estimators=50,
            max_depth=10,
            random_state=42
        )
        self.model.fit(X, labels)
        
        # Save model
        os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
        joblib.dump(self.model, self.model_path)
        joblib.dump(self.vectorizer, self.vectorizer_path)
        
        logger.info(f"Initial model trained and saved to {self.model_path}")
    
    def get_last_watermark(self) -> datetime:
        """Get the last processed timestamp from classified_logs."""
        try:
            result = self.client.execute(
                "SELECT max(timestamp) FROM classified_logs"
            )
            if result[0][0]:
                return result[0][0]
        except Exception as e:
            logger.warning(f"Could not get watermark: {e}")
        
        # Default: start from 1 hour ago
        return datetime.now().replace(microsecond=0) - \
               __import__('datetime').timedelta(hours=1)
    
    def fetch_new_logs(self) -> List[Dict[str, Any]]:
        """
        Fetch new raw logs that haven't been classified yet.
        
        Returns:
            List of log dictionaries
        """
        query = f"""
        SELECT 
            timestamp,
            message,
            source,
            level,
            service,
            host,
            metadata
        FROM raw_logs
        WHERE timestamp > %(watermark)s
        ORDER BY timestamp ASC
        LIMIT {self.batch_size}
        """
        
        try:
            result = self.client.execute(
                query,
                {'watermark': self.watermark},
                with_column_types=True
            )
            
            # Parse results
            columns = [col[0] for col in result[1]]
            logs = []
            for row in result[0]:
                log = dict(zip(columns, row))
                logs.append(log)
            
            logger.info(f"Fetched {len(logs)} new logs")
            return logs
            
        except Exception as e:
            logger.error(f"Error fetching logs: {e}")
            return []
    
    def classify_logs(self, logs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Classify a batch of logs.
        
        Args:
            logs: List of log dictionaries
            
        Returns:
            List of classified log dictionaries
        """
        if not logs:
            return []
        
        # Extract messages
        messages = [log['message'] for log in logs]
        
        # Vectorize
        X = self.vectorizer.transform(messages)
        
        # Predict
        predictions = self.model.predict(X)
        probabilities = self.model.predict_proba(X)
        
        # Determine severity based on level and classification
        severity_map = {
            'CRITICAL': 'critical',
            'ERROR': 'high',
            'WARN': 'medium',
            'INFO': 'low',
            'DEBUG': 'low'
        }
        
        # Build classified logs
        classified = []
        for i, log in enumerate(logs):
            # Hash of raw log for deduplication
            raw_hash = hashlib.md5(
                f"{log['timestamp']}{log['message']}".encode()
            ).hexdigest()
            
            classification = predictions[i]
            confidence = probabilities[i].max()
            
            # Determine severity
            severity = severity_map.get(log['level'], 'low')
            if classification == 'incident':
                severity = 'critical' if log['level'] == 'CRITICAL' else 'high'
            elif classification == 'preventive_action':
                severity = 'medium'
            
            # Generate suggestions (simple rules for now)
            suggestions = self.generate_suggestions(log, classification)
            
            classified_log = {
                'timestamp': log['timestamp'],
                'raw_log_hash': raw_hash,
                'message': log['message'],
                'source': log['source'],
                'classification': classification,
                'confidence': float(confidence),
                'severity': severity,
                'model_version': 'rf_v1',
                'classified_at': datetime.now(),
                'suggestions': suggestions['suggestions'],
                'root_cause': suggestions['root_cause'],
                'recommended_action': suggestions['action'],
                'features': {}  # Empty map for now
            }
            
            classified.append(classified_log)
        
        logger.info(f"Classified {len(classified)} logs")
        return classified
    
    def generate_suggestions(
        self,
        log: Dict[str, Any],
        classification: str
    ) -> Dict[str, str]:
        """
        Generate AI suggestions based on log and classification.
        
        This is a simple rule-based system for now.
        Can be replaced with LLM later.
        """
        message = log['message'].lower()
        
        if classification == 'incident':
            if 'connection refused' in message or 'unreachable' in message:
                return {
                    'suggestions': 'Network connectivity issue detected',
                    'root_cause': 'Service or network is down',
                    'action': 'Check network connectivity and service status'
                }
            elif 'out of memory' in message or 'oom' in message:
                return {
                    'suggestions': 'Memory exhaustion detected',
                    'root_cause': 'Insufficient memory or memory leak',
                    'action': 'Increase memory allocation or investigate memory leak'
                }
            elif 'timeout' in message:
                return {
                    'suggestions': 'Timeout issue detected',
                    'root_cause': 'Slow response or deadlock',
                    'action': 'Check downstream services and database queries'
                }
            else:
                return {
                    'suggestions': 'Incident detected requiring attention',
                    'root_cause': 'Unknown - requires investigation',
                    'action': 'Review logs and investigate root cause'
                }
        
        elif classification == 'preventive_action':
            if 'high' in message or 'usage' in message:
                return {
                    'suggestions': 'Resource usage nearing threshold',
                    'root_cause': 'Increased load or resource constraint',
                    'action': 'Monitor resource usage and scale if needed'
                }
            elif 'slow' in message or 'latency' in message:
                return {
                    'suggestions': 'Performance degradation detected',
                    'root_cause': 'Slow queries or high load',
                    'action': 'Optimize queries or increase capacity'
                }
            else:
                return {
                    'suggestions': 'Potential issue requiring monitoring',
                    'root_cause': 'Early warning sign',
                    'action': 'Monitor closely and prepare for scaling'
                }
        
        else:  # normal
            return {
                'suggestions': '',
                'root_cause': '',
                'action': ''
            }
    
    def insert_classified_logs(self, classified_logs: List[Dict[str, Any]]):
        """Insert classified logs into ClickHouse."""
        if not classified_logs:
            return
        
        try:
            self.client.execute(
                """
                INSERT INTO classified_logs (
                    timestamp, raw_log_hash, message, source,
                    classification, confidence, severity,
                    model_version, classified_at,
                    suggestions, root_cause, recommended_action,
                    features
                ) VALUES
                """,
                classified_logs
            )
            logger.info(f"Inserted {len(classified_logs)} classified logs")
            
            # Update watermark
            self.watermark = max(log['timestamp'] for log in classified_logs)
            
        except Exception as e:
            logger.error(f"Error inserting classified logs: {e}")
    
    def run(self):
        """Main processing loop."""
        logger.info("Starting lightweight classifier agent...")
        logger.info(f"Batch size: {self.batch_size}, Poll interval: {self.poll_interval}s")
        
        try:
            while True:
                start_time = time.time()
                
                # 1. Fetch new logs
                new_logs = self.fetch_new_logs()
                
                # 2. Classify logs
                if new_logs:
                    classified = self.classify_logs(new_logs)
                    
                    # 3. Insert classified logs
                    self.insert_classified_logs(classified)
                    
                    # Log stats
                    processing_time = time.time() - start_time
                    throughput = len(new_logs) / processing_time if processing_time > 0 else 0
                    logger.info(
                        f"Processed {len(new_logs)} logs in {processing_time:.2f}s "
                        f"({throughput:.0f} logs/sec)"
                    )
                else:
                    logger.debug("No new logs to process")
                
                # 4. Sleep until next poll
                elapsed = time.time() - start_time
                sleep_time = max(0, self.poll_interval - elapsed)
                if sleep_time > 0:
                    time.sleep(sleep_time)
                
        except KeyboardInterrupt:
            logger.info("Shutting down classifier agent...")
        except Exception as e:
            logger.error(f"Fatal error: {e}", exc_info=True)
            sys.exit(1)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Lightweight Classifier Agent for SentinelLLM'
    )
    parser.add_argument(
        '--clickhouse-host',
        default=os.getenv('CLICKHOUSE_HOST', 'localhost'),
        help='ClickHouse host'
    )
    parser.add_argument(
        '--clickhouse-port',
        type=int,
        default=int(os.getenv('CLICKHOUSE_PORT', 9000)),
        help='ClickHouse port'
    )
    parser.add_argument(
        '--batch-size',
        type=int,
        default=5000,
        help='Number of logs to process per batch'
    )
    parser.add_argument(
        '--interval',
        type=int,
        default=10,
        help='Seconds between polling'
    )
    parser.add_argument(
        '--model-path',
        default='models/classifier.joblib',
        help='Path to pre-trained model'
    )
    parser.add_argument(
        '--vectorizer-path',
        default='models/vectorizer.joblib',
        help='Path to pre-trained vectorizer'
    )
    
    args = parser.parse_args()
    
    # Create classifier
    classifier = LightweightClassifier(
        clickhouse_host=args.clickhouse_host,
        clickhouse_port=args.clickhouse_port,
        model_path=args.model_path,
        vectorizer_path=args.vectorizer_path,
        batch_size=args.batch_size,
        poll_interval=args.interval
    )
    
    # Run
    classifier.run()


if __name__ == '__main__':
    main()
