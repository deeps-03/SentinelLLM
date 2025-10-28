#!/usr/bin/env python3
"""
ClickHouse AI Training Pipeline
Fetch historical log data from ClickHouse for ML model training and analysis
"""

import os
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
from clickhouse_driver import Client
import pickle
import json
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import LabelEncoder
import xgboost as xgb
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
CLICKHOUSE_HOST = os.getenv('CLICKHOUSE_HOST', 'localhost')
CLICKHOUSE_PORT = int(os.getenv('CLICKHOUSE_PORT', '9000'))
CLICKHOUSE_USER = os.getenv('CLICKHOUSE_USER', 'default')
CLICKHOUSE_PASSWORD = os.getenv('CLICKHOUSE_PASSWORD', '')
CLICKHOUSE_DATABASE = os.getenv('CLICKHOUSE_DATABASE', 'sentinel_logs')


class ClickHouseMLPipeline:
    """ML training pipeline using ClickHouse historical data"""
    
    def __init__(self):
        self.client = None
        self.connect()
    
    def connect(self):
        """Connect to ClickHouse"""
        print(f"🔗 Connecting to ClickHouse at {CLICKHOUSE_HOST}:{CLICKHOUSE_PORT}")
        self.client = Client(
            host=CLICKHOUSE_HOST,
            port=CLICKHOUSE_PORT,
            database=CLICKHOUSE_DATABASE,
            user=CLICKHOUSE_USER,
            password=CLICKHOUSE_PASSWORD
        )
        print("✅ Connected to ClickHouse")
    
    def fetch_training_data(self, days: int = 90, limit: int = 1000000) -> pd.DataFrame:
        """
        Fetch training data from ClickHouse
        
        Args:
            days: Number of days of historical data
            limit: Maximum number of rows to fetch
        
        Returns:
            DataFrame with training data
        """
        print(f"📊 Fetching training data (last {days} days, limit {limit:,} rows)...")
        
        query = f'''
        SELECT 
            timestamp,
            message,
            classification,
            source,
            level,
            confidence,
            toHour(timestamp) as hour_of_day,
            toDayOfWeek(timestamp) as day_of_week,
            toStartOfHour(timestamp) as hour_bucket
        FROM {CLICKHOUSE_DATABASE}.logs
        WHERE timestamp >= now() - INTERVAL {days} DAY
            AND classification != ''
            AND message != ''
        ORDER BY timestamp DESC
        LIMIT {limit}
        '''
        
        results = self.client.execute(query)
        
        df = pd.DataFrame(results, columns=[
            'timestamp', 'message', 'classification', 'source', 'level',
            'confidence', 'hour_of_day', 'day_of_week', 'hour_bucket'
        ])
        
        print(f"✅ Fetched {len(df):,} rows")
        print(f"\nClassification distribution:")
        print(df['classification'].value_counts())
        
        return df
    
    def get_anomaly_patterns(self, days: int = 30, min_occurrences: int = 5) -> pd.DataFrame:
        """Find recurring anomaly patterns"""
        print(f"\n🔍 Analyzing anomaly patterns (last {days} days)...")
        
        query = f'''
        SELECT 
            anomaly_type,
            substring(message, 1, 100) as pattern,
            count() as occurrences,
            avg(score) as avg_score,
            max(score) as max_score,
            min(timestamp) as first_seen,
            max(timestamp) as last_seen,
            groupArray(severity) as severities
        FROM {CLICKHOUSE_DATABASE}.anomalies
        WHERE timestamp >= now() - INTERVAL {days} DAY
        GROUP BY anomaly_type, pattern
        HAVING occurrences >= {min_occurrences}
        ORDER BY occurrences DESC
        LIMIT 100
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'anomaly_type', 'pattern', 'occurrences', 'avg_score',
            'max_score', 'first_seen', 'last_seen', 'severities'
        ])
        
        print(f"✅ Found {len(df)} recurring anomaly patterns")
        return df
    
    def get_temporal_statistics(self, days: int = 7) -> pd.DataFrame:
        """Get hourly log statistics"""
        print(f"\n📈 Computing temporal statistics (last {days} days)...")
        
        query = f'''
        SELECT 
            toStartOfHour(timestamp) as hour,
            classification,
            source,
            count() as log_count,
            avg(confidence) as avg_confidence,
            countIf(classification = 'incident') as incident_count,
            countIf(classification = 'preventive_action') as warning_count,
            countIf(classification = 'normal') as normal_count
        FROM {CLICKHOUSE_DATABASE}.logs
        WHERE timestamp >= now() - INTERVAL {days} DAY
        GROUP BY hour, classification, source
        ORDER BY hour DESC
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'hour', 'classification', 'source', 'log_count',
            'avg_confidence', 'incident_count', 'warning_count', 'normal_count'
        ])
        
        print(f"✅ Computed statistics for {len(df)} time buckets")
        return df
    
    def get_service_health_metrics(self, days: int = 7) -> pd.DataFrame:
        """Analyze service health patterns"""
        print(f"\n💊 Analyzing service health (last {days} days)...")
        
        query = f'''
        SELECT 
            source,
            toHour(timestamp) as hour_of_day,
            classification,
            count() as total_logs,
            avg(confidence) as avg_confidence,
            countIf(classification = 'incident') * 100.0 / count() as incident_rate,
            countIf(classification = 'preventive_action') * 100.0 / count() as warning_rate
        FROM {CLICKHOUSE_DATABASE}.logs
        WHERE timestamp >= now() - INTERVAL {days} DAY
        GROUP BY source, hour_of_day, classification
        ORDER BY source, hour_of_day
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'source', 'hour_of_day', 'classification', 'total_logs',
            'avg_confidence', 'incident_rate', 'warning_rate'
        ])
        
        print(f"✅ Analyzed {df['source'].nunique()} services")
        return df
    
    def train_xgboost_model(self, df: pd.DataFrame, output_dir: str = '.') -> Dict:
        """
        Train XGBoost model on ClickHouse data
        
        Args:
            df: DataFrame with training data
            output_dir: Directory to save models
        
        Returns:
            Dictionary with training metrics
        """
        print(f"\n🤖 Training XGBoost model on {len(df):,} samples...")
        
        # Prepare features
        X = df['message'].values
        y = df['classification'].values
        
        # Create and fit vectorizer
        print("📝 Creating TF-IDF vectorizer...")
        vectorizer = TfidfVectorizer(max_features=5000, ngram_range=(1, 2))
        X_vectorized = vectorizer.fit_transform(X)
        
        # Create and fit label encoder
        label_encoder = LabelEncoder()
        y_encoded = label_encoder.fit_transform(y)
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X_vectorized, y_encoded, test_size=0.2, random_state=42, stratify=y_encoded
        )
        
        print(f"📊 Training set: {X_train.shape[0]:,} samples")
        print(f"📊 Test set: {X_test.shape[0]:,} samples")
        
        # Train XGBoost
        print("🚀 Training XGBoost classifier...")
        model = xgb.XGBClassifier(
            n_estimators=200,
            max_depth=7,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            eval_metric='mlogloss'
        )
        
        model.fit(
            X_train, y_train,
            eval_set=[(X_test, y_test)],
            verbose=True
        )
        
        # Evaluate
        train_score = model.score(X_train, y_train)
        test_score = model.score(X_test, y_test)
        
        print(f"\n✅ Training accuracy: {train_score:.4f}")
        print(f"✅ Test accuracy: {test_score:.4f}")
        
        # Save models
        print(f"\n💾 Saving models to {output_dir}/")
        
        with open(f'{output_dir}/vectorizer_clickhouse.pkl', 'wb') as f:
            pickle.dump(vectorizer, f)
        
        with open(f'{output_dir}/label_encoder_clickhouse.pkl', 'wb') as f:
            pickle.dump(label_encoder, f)
        
        with open(f'{output_dir}/xgboost_model_clickhouse.pkl', 'wb') as f:
            pickle.dump(model, f)
        
        print("✅ Models saved successfully")
        
        return {
            'train_accuracy': train_score,
            'test_accuracy': test_score,
            'train_samples': X_train.shape[0],
            'test_samples': X_test.shape[0],
            'features': X_vectorized.shape[1],
            'classes': list(label_encoder.classes_)
        }
    
    def export_dataset_for_external_training(
        self, 
        output_file: str = 'training_data.csv',
        days: int = 90,
        limit: int = 1000000
    ):
        """Export training dataset to CSV for external use"""
        print(f"\n📤 Exporting dataset to {output_file}...")
        
        df = self.fetch_training_data(days=days, limit=limit)
        df.to_csv(output_file, index=False)
        
        print(f"✅ Exported {len(df):,} rows to {output_file}")
        print(f"📊 File size: {os.path.getsize(output_file) / 1024 / 1024:.2f} MB")
        
        return output_file
    
    def get_model_performance_over_time(self, days: int = 30) -> pd.DataFrame:
        """Analyze classification confidence over time"""
        print(f"\n📊 Analyzing model performance over time ({days} days)...")
        
        query = f'''
        SELECT 
            toDate(timestamp) as date,
            classification,
            count() as total,
            avg(confidence) as avg_confidence,
            quantile(0.5)(confidence) as median_confidence,
            quantile(0.95)(confidence) as p95_confidence,
            min(confidence) as min_confidence,
            max(confidence) as max_confidence
        FROM {CLICKHOUSE_DATABASE}.logs
        WHERE timestamp >= now() - INTERVAL {days} DAY
            AND confidence > 0
        GROUP BY date, classification
        ORDER BY date DESC, classification
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'date', 'classification', 'total', 'avg_confidence',
            'median_confidence', 'p95_confidence', 'min_confidence', 'max_confidence'
        ])
        
        print(f"✅ Analyzed {len(df)} date-classification combinations")
        return df
    
    def get_database_statistics(self) -> Dict:
        """Get ClickHouse database statistics"""
        print("\n📊 Fetching database statistics...")
        
        stats = {}
        
        # Total logs count
        result = self.client.execute(f'SELECT count() FROM {CLICKHOUSE_DATABASE}.logs')
        stats['total_logs'] = result[0][0]
        
        # Total anomalies count
        result = self.client.execute(f'SELECT count() FROM {CLICKHOUSE_DATABASE}.anomalies')
        stats['total_anomalies'] = result[0][0]
        
        # Date range
        result = self.client.execute(f'''
            SELECT min(timestamp), max(timestamp) 
            FROM {CLICKHOUSE_DATABASE}.logs
        ''')
        stats['oldest_log'] = result[0][0]
        stats['newest_log'] = result[0][1]
        
        # Storage size
        result = self.client.execute(f'''
            SELECT 
                sum(bytes_on_disk) as total_bytes,
                sum(rows) as total_rows
            FROM system.parts
            WHERE database = '{CLICKHOUSE_DATABASE}'
                AND active
        ''')
        stats['storage_bytes'] = result[0][0]
        stats['storage_mb'] = result[0][0] / 1024 / 1024
        stats['storage_gb'] = result[0][0] / 1024 / 1024 / 1024
        
        # Compression ratio
        result = self.client.execute(f'''
            SELECT 
                sum(data_uncompressed_bytes) as uncompressed,
                sum(data_compressed_bytes) as compressed
            FROM system.parts
            WHERE database = '{CLICKHOUSE_DATABASE}'
                AND active
        ''')
        if result[0][0] and result[0][1]:
            stats['compression_ratio'] = result[0][0] / result[0][1]
        else:
            stats['compression_ratio'] = 0
        
        print("\n📊 Database Statistics:")
        print(f"  Total logs: {stats['total_logs']:,}")
        print(f"  Total anomalies: {stats['total_anomalies']:,}")
        print(f"  Date range: {stats['oldest_log']} to {stats['newest_log']}")
        print(f"  Storage: {stats['storage_gb']:.2f} GB")
        print(f"  Compression ratio: {stats['compression_ratio']:.2f}x")
        
        return stats


def main():
    """Main execution"""
    print("🚀 ClickHouse ML Training Pipeline")
    print("=" * 60)
    
    pipeline = ClickHouseMLPipeline()
    
    # Get database statistics
    stats = pipeline.get_database_statistics()
    
    if stats['total_logs'] < 100:
        print("\n⚠️  Warning: Very few logs in database. Generate more data first.")
        print("   Run log producers to populate the database with more training data.")
        return
    
    # Fetch training data
    df = pipeline.fetch_training_data(days=90, limit=500000)
    
    # Get anomaly patterns
    anomalies_df = pipeline.get_anomaly_patterns(days=30)
    if len(anomalies_df) > 0:
        print("\n🔝 Top 5 anomaly patterns:")
        print(anomalies_df.head()[['anomaly_type', 'pattern', 'occurrences', 'avg_score']])
    
    # Get temporal statistics
    temporal_df = pipeline.get_temporal_statistics(days=7)
    
    # Get service health metrics
    health_df = pipeline.get_service_health_metrics(days=7)
    
    # Get model performance over time
    performance_df = pipeline.get_model_performance_over_time(days=30)
    
    # Train new model if we have enough data
    if len(df) >= 1000:
        print("\n" + "=" * 60)
        metrics = pipeline.train_xgboost_model(df, output_dir='./models_clickhouse')
        
        print("\n📈 Training Metrics:")
        for key, value in metrics.items():
            print(f"  {key}: {value}")
    else:
        print(f"\n⚠️  Need at least 1000 samples for training, found {len(df)}")
    
    # Export dataset
    print("\n" + "=" * 60)
    pipeline.export_dataset_for_external_training(
        output_file='clickhouse_training_data.csv',
        days=90,
        limit=100000
    )
    
    print("\n✅ Pipeline completed successfully!")


if __name__ == "__main__":
    main()
