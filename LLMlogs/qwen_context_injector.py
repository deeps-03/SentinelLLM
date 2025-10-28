"""
Qwen Context Injection - ClickHouse RAG System
==============================================
Retrieval-Augmented Generation for Qwen LLM using ClickHouse.

Workflow:
1. When Qwen needs to classify a log, query ClickHouse for similar past logs
2. Inject these examples as context into Qwen's prompt
3. Qwen uses historical patterns to make better predictions

This implements RAG (Retrieval-Augmented Generation) for log analysis.
"""

import os
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from clickhouse_driver import Client as ClickHouseClient

class QwenContextInjector:
    """
    Provides historical context to Qwen from ClickHouse for better predictions.
    Implements RAG (Retrieval-Augmented Generation) pattern.
    """
    
    def __init__(self):
        # ClickHouse configuration
        self.clickhouse_host = os.getenv('CLICKHOUSE_HOST', 'clickhouse')
        self.clickhouse_port = int(os.getenv('CLICKHOUSE_PORT', '9000'))
        self.clickhouse_db = os.getenv('CLICKHOUSE_DB', 'sentinellm')
        
        # RAG configuration
        self.max_context_examples = int(os.getenv('MAX_CONTEXT_EXAMPLES', '5'))
        self.min_confidence = float(os.getenv('CONTEXT_MIN_CONFIDENCE', '0.8'))
        self.lookback_days = int(os.getenv('CONTEXT_LOOKBACK_DAYS', '7'))
        self.similarity_threshold = float(os.getenv('SIMILARITY_THRESHOLD', '0.4'))
        
        # ClickHouse client
        self.client = None
        
    def connect(self):
        """Connect to ClickHouse."""
        try:
            self.client = ClickHouseClient(
                host=self.clickhouse_host,
                port=self.clickhouse_port,
                database=self.clickhouse_db
            )
            self.client.execute('SELECT 1')
            print(f"✅ Connected to ClickHouse for context injection")
            return True
        except Exception as e:
            print(f"❌ Failed to connect to ClickHouse: {e}")
            return False
    
    def find_similar_logs(self, log_message: str, source: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Find similar historical logs using ClickHouse's ngram similarity.
        Uses ngramDistance for fast text similarity.
        """
        cutoff_date = datetime.now() - timedelta(days=self.lookback_days)
        
        # Build query with optional source filter
        source_filter = f"AND source = '{source}'" if source else ""
        
        query = f"""
        SELECT 
            message,
            classification,
            confidence,
            severity,
            category,
            subcategory,
            timestamp,
            ngramDistance(message, %(target_message)s) AS similarity
        FROM sentinellm.classified_logs
        WHERE timestamp >= %(cutoff_date)s
          AND confidence >= %(min_confidence)s
          {source_filter}
          AND message != ''
        ORDER BY similarity ASC
        LIMIT %(max_examples)s
        """
        
        params = {
            'target_message': log_message,
            'cutoff_date': cutoff_date.strftime('%Y-%m-%d %H:%M:%S'),
            'min_confidence': self.min_confidence,
            'max_examples': self.max_context_examples
        }
        
        try:
            result = self.client.execute(query, params)
            
            similar_logs = []
            for row in result:
                # Filter by similarity threshold
                if row[7] <= self.similarity_threshold:  # Lower distance = more similar
                    similar_logs.append({
                        'message': row[0],
                        'classification': row[1],
                        'confidence': row[2],
                        'severity': row[3],
                        'category': row[4],
                        'subcategory': row[5],
                        'timestamp': row[6],
                        'similarity': row[7]
                    })
            
            return similar_logs
        
        except Exception as e:
            print(f"⚠️  Error finding similar logs: {e}")
            return []
    
    def get_classification_examples(self, classification: str, limit: int = 3) -> List[Dict[str, Any]]:
        """
        Get representative examples for a specific classification.
        Used to show Qwen what each class looks like.
        """
        cutoff_date = datetime.now() - timedelta(days=self.lookback_days)
        
        query = f"""
        SELECT 
            message,
            classification,
            confidence,
            severity
        FROM sentinellm.classified_logs
        WHERE classification = %(classification)s
          AND timestamp >= %(cutoff_date)s
          AND confidence >= %(min_confidence)s
        ORDER BY confidence DESC
        LIMIT %(limit)s
        """
        
        params = {
            'classification': classification,
            'cutoff_date': cutoff_date.strftime('%Y-%m-%d %H:%M:%S'),
            'min_confidence': self.min_confidence,
            'limit': limit
        }
        
        try:
            result = self.client.execute(query, params)
            return [
                {
                    'message': row[0],
                    'classification': row[1],
                    'confidence': row[2],
                    'severity': row[3]
                }
                for row in result
            ]
        except Exception as e:
            print(f"⚠️  Error getting classification examples: {e}")
            return []
    
    def get_error_patterns(self, source: Optional[str] = None) -> Dict[str, List[str]]:
        """
        Get common error patterns by classification.
        Helps Qwen understand typical patterns.
        """
        cutoff_date = datetime.now() - timedelta(days=self.lookback_days)
        source_filter = f"AND source = '{source}'" if source else ""
        
        query = f"""
        SELECT 
            classification,
            groupArray(3)(message) AS example_messages,
            count() AS frequency
        FROM sentinellm.classified_logs
        WHERE timestamp >= %(cutoff_date)s
          AND confidence >= %(min_confidence)s
          {source_filter}
        GROUP BY classification
        ORDER BY frequency DESC
        LIMIT 10
        """
        
        params = {
            'cutoff_date': cutoff_date.strftime('%Y-%m-%d %H:%M:%S'),
            'min_confidence': self.min_confidence
        }
        
        try:
            result = self.client.execute(query, params)
            patterns = {}
            for row in result:
                patterns[row[0]] = {
                    'examples': row[1],
                    'frequency': row[2]
                }
            return patterns
        except Exception as e:
            print(f"⚠️  Error getting error patterns: {e}")
            return {}
    
    def build_qwen_prompt_with_context(
        self, 
        log_message: str, 
        source: Optional[str] = None,
        include_patterns: bool = True
    ) -> str:
        """
        Build enriched prompt for Qwen with historical context.
        This is the main RAG function.
        """
        # Find similar historical logs
        similar_logs = self.find_similar_logs(log_message, source)
        
        # Build prompt
        prompt_parts = []
        
        # System instruction
        prompt_parts.append(
            "You are an expert log analyzer. Classify the following log message based on historical patterns.\n"
        )
        
        # Add similar logs as context
        if similar_logs:
            prompt_parts.append("\n📚 HISTORICAL CONTEXT (Similar logs from the past):\n")
            for i, log in enumerate(similar_logs, 1):
                prompt_parts.append(
                    f"{i}. Message: {log['message'][:200]}...\n"
                    f"   Classification: {log['classification']}\n"
                    f"   Confidence: {log['confidence']:.2f}\n"
                    f"   Severity: {log['severity']}\n"
                    f"   Similarity: {1 - log['similarity']:.2f}\n"
                )
        
        # Add error patterns
        if include_patterns:
            patterns = self.get_error_patterns(source)
            if patterns:
                prompt_parts.append("\n📊 COMMON PATTERNS:\n")
                for classification, data in patterns.items():
                    prompt_parts.append(
                        f"- {classification} ({data['frequency']} occurrences)\n"
                    )
        
        # Add the actual log to classify
        prompt_parts.append(f"\n🎯 LOG TO CLASSIFY:\n{log_message}\n")
        
        # Instructions
        prompt_parts.append(
            "\nBased on the historical context above, classify this log message.\n"
            "Provide:\n"
            "1. Classification (e.g., error, warning, info, critical, anomaly)\n"
            "2. Confidence (0.0 to 1.0)\n"
            "3. Severity (critical, high, medium, low)\n"
            "4. Brief reasoning\n"
        )
        
        return "".join(prompt_parts)
    
    def get_classification_stats(self) -> Dict[str, Any]:
        """
        Get statistics about classifications for context.
        Helps Qwen understand the distribution of log types.
        """
        cutoff_date = datetime.now() - timedelta(days=self.lookback_days)
        
        query = f"""
        SELECT 
            classification,
            count() AS total,
            avg(confidence) AS avg_confidence,
            countIf(is_anomaly = 1) AS anomaly_count
        FROM sentinellm.classified_logs
        WHERE timestamp >= %(cutoff_date)s
        GROUP BY classification
        ORDER BY total DESC
        """
        
        params = {
            'cutoff_date': cutoff_date.strftime('%Y-%m-%d %H:%M:%S')
        }
        
        try:
            result = self.client.execute(query, params)
            stats = {}
            for row in result:
                stats[row[0]] = {
                    'total': row[1],
                    'avg_confidence': row[2],
                    'anomaly_count': row[3]
                }
            return stats
        except Exception as e:
            print(f"⚠️  Error getting classification stats: {e}")
            return {}
    
    def get_recent_anomalies(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get recent anomalies for context.
        Helps Qwen identify unusual patterns.
        """
        cutoff_date = datetime.now() - timedelta(days=1)
        
        query = f"""
        SELECT 
            message,
            anomaly_type,
            anomaly_score,
            severity,
            timestamp
        FROM sentinellm.anomalies
        WHERE timestamp >= %(cutoff_date)s
        ORDER BY anomaly_score DESC
        LIMIT %(limit)s
        """
        
        params = {
            'cutoff_date': cutoff_date.strftime('%Y-%m-%d %H:%M:%S'),
            'limit': limit
        }
        
        try:
            result = self.client.execute(query, params)
            return [
                {
                    'message': row[0],
                    'anomaly_type': row[1],
                    'anomaly_score': row[2],
                    'severity': row[3],
                    'timestamp': row[4]
                }
                for row in result
            ]
        except Exception as e:
            print(f"⚠️  Error getting recent anomalies: {e}")
            return []

# Example usage
if __name__ == "__main__":
    injector = QwenContextInjector()
    
    if injector.connect():
        # Example log message
        test_log = "ERROR: Database connection timeout after 30s on host db-prod-01"
        
        # Build enriched prompt
        prompt = injector.build_qwen_prompt_with_context(test_log, source="app-server-01")
        
        print("="*80)
        print("🤖 QWEN PROMPT WITH HISTORICAL CONTEXT")
        print("="*80)
        print(prompt)
        print("="*80)
        
        # Get stats
        stats = injector.get_classification_stats()
        print("\n📊 Classification Statistics:")
        for cls, data in stats.items():
            print(f"   - {cls}: {data['total']} logs, avg confidence: {data['avg_confidence']:.2f}")
        
        # Get recent anomalies
        anomalies = injector.get_recent_anomalies(limit=5)
        print(f"\n🚨 Recent Anomalies: {len(anomalies)}")
        for anomaly in anomalies:
            print(f"   - {anomaly['anomaly_type']}: {anomaly['message'][:100]}...")
