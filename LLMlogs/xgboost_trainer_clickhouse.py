"""
XGBoost Training Pipeline - ClickHouse Edition
==============================================
Trains XGBoost classifier using historical logs from ClickHouse.
Improves model accuracy over time by learning from past patterns.

Workflow:
1. Fetch historical logs from ClickHouse
2. Extract features from log messages
3. Balance dataset (handle class imbalance)
4. Train XGBoost model
5. Evaluate and compare with current model
6. Export model for deployment
"""

import os
import json
import pickle
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Any
from collections import Counter

import numpy as np
import pandas as pd
from clickhouse_driver import Client as ClickHouseClient
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
import xgboost as xgb

class ClickHouseXGBoostTrainer:
    """
    Trains XGBoost models using historical data from ClickHouse.
    """
    
    def __init__(self):
        # ClickHouse configuration
        self.clickhouse_host = os.getenv('CLICKHOUSE_HOST', 'clickhouse')
        self.clickhouse_port = int(os.getenv('CLICKHOUSE_PORT', '9000'))
        self.clickhouse_db = os.getenv('CLICKHOUSE_DB', 'sentinellm')
        
        # Training configuration
        self.min_confidence = float(os.getenv('TRAINING_MIN_CONFIDENCE', '0.75'))
        self.training_days = int(os.getenv('TRAINING_DAYS', '30'))
        self.min_samples_per_class = int(os.getenv('MIN_SAMPLES_PER_CLASS', '100'))
        self.test_size = float(os.getenv('TEST_SIZE', '0.2'))
        
        # Model configuration
        self.xgb_params = {
            'objective': 'multi:softmax',
            'num_class': 0,  # Set dynamically
            'max_depth': 6,
            'learning_rate': 0.1,
            'n_estimators': 100,
            'subsample': 0.8,
            'colsample_bytree': 0.8,
            'random_state': 42
        }
        
        # Feature extraction
        self.vectorizer = TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 3),
            min_df=5,
            max_df=0.8
        )
        
        # Model metadata
        self.model_version = f"v{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.model_name = "xgboost_log_classifier"
        
        # ClickHouse client
        self.client = None
        
    def connect_clickhouse(self):
        """Connect to ClickHouse."""
        try:
            self.client = ClickHouseClient(
                host=self.clickhouse_host,
                port=self.clickhouse_port,
                database=self.clickhouse_db
            )
            self.client.execute('SELECT 1')
            print(f"✅ Connected to ClickHouse at {self.clickhouse_host}:{self.clickhouse_port}")
            return True
        except Exception as e:
            print(f"❌ Failed to connect to ClickHouse: {e}")
            return False
    
    def fetch_training_data(self) -> pd.DataFrame:
        """
        Fetch training data from ClickHouse.
        Uses classified_logs table with high-confidence predictions.
        """
        print(f"\n📊 Fetching training data from ClickHouse...")
        print(f"   - Time range: Last {self.training_days} days")
        print(f"   - Min confidence: {self.min_confidence}")
        
        cutoff_date = datetime.now() - timedelta(days=self.training_days)
        
        query = f"""
        SELECT 
            message,
            classification,
            confidence,
            source,
            severity,
            category,
            subcategory,
            timestamp
        FROM sentinellm.classified_logs
        WHERE timestamp >= '{cutoff_date.strftime('%Y-%m-%d %H:%M:%S')}'
          AND confidence >= {self.min_confidence}
          AND classification != ''
          AND message != ''
        ORDER BY timestamp DESC
        LIMIT 100000
        """
        
        try:
            result = self.client.execute(query)
            df = pd.DataFrame(result, columns=[
                'message', 'classification', 'confidence', 'source', 
                'severity', 'category', 'subcategory', 'timestamp'
            ])
            
            print(f"✅ Fetched {len(df)} logs from ClickHouse")
            print(f"\n📈 Class distribution:")
            class_counts = df['classification'].value_counts()
            for cls, count in class_counts.items():
                print(f"   - {cls}: {count}")
            
            return df
        
        except Exception as e:
            print(f"❌ Error fetching training data: {e}")
            return pd.DataFrame()
    
    def balance_dataset(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Balance the dataset by undersampling majority classes.
        Keeps classes with enough samples.
        """
        print(f"\n⚖️  Balancing dataset...")
        
        # Filter classes with minimum samples
        class_counts = df['classification'].value_counts()
        valid_classes = class_counts[class_counts >= self.min_samples_per_class].index
        df_filtered = df[df['classification'].isin(valid_classes)]
        
        print(f"   - Kept {len(valid_classes)} classes with >= {self.min_samples_per_class} samples")
        print(f"   - Removed {len(df) - len(df_filtered)} samples from rare classes")
        
        # Balance by undersampling
        balanced_dfs = []
        min_samples = min(class_counts[valid_classes])
        target_samples = min(min_samples, 10000)  # Cap at 10k per class
        
        for cls in valid_classes:
            class_df = df_filtered[df_filtered['classification'] == cls]
            if len(class_df) > target_samples:
                class_df = class_df.sample(n=target_samples, random_state=42)
            balanced_dfs.append(class_df)
        
        balanced_df = pd.concat(balanced_dfs, ignore_index=True)
        balanced_df = balanced_df.sample(frac=1, random_state=42)  # Shuffle
        
        print(f"✅ Balanced dataset: {len(balanced_df)} samples across {len(valid_classes)} classes")
        return balanced_df
    
    def engineer_features(self, df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """
        Extract features from log messages.
        Combines TF-IDF with additional engineered features.
        """
        print(f"\n🔧 Engineering features...")
        
        # TF-IDF features
        tfidf_features = self.vectorizer.fit_transform(df['message'])
        print(f"   - TF-IDF features: {tfidf_features.shape[1]}")
        
        # Additional features
        additional_features = []
        
        # Message length
        message_lengths = df['message'].str.len().values.reshape(-1, 1)
        additional_features.append(message_lengths)
        
        # Word count
        word_counts = df['message'].str.split().str.len().values.reshape(-1, 1)
        additional_features.append(word_counts)
        
        # Confidence score
        confidences = df['confidence'].values.reshape(-1, 1)
        additional_features.append(confidences)
        
        # Severity encoding (one-hot)
        severity_dummies = pd.get_dummies(df['severity'], prefix='severity')
        additional_features.append(severity_dummies.values)
        
        # Source encoding (frequency encoding)
        source_freq = df['source'].map(df['source'].value_counts(normalize=True)).values.reshape(-1, 1)
        additional_features.append(source_freq)
        
        # Combine all features
        additional_features_array = np.hstack(additional_features)
        print(f"   - Additional features: {additional_features_array.shape[1]}")
        
        # Combine TF-IDF with additional features
        from scipy.sparse import hstack
        X = hstack([tfidf_features, additional_features_array])
        
        # Labels
        y = df['classification'].values
        
        print(f"✅ Feature matrix shape: {X.shape}")
        return X, y
    
    def train_model(self, X, y) -> xgb.XGBClassifier:
        """Train XGBoost classifier."""
        print(f"\n🚀 Training XGBoost model...")
        
        # Split data
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=self.test_size, random_state=42, stratify=y
        )
        
        print(f"   - Training samples: {X_train.shape[0]}")
        print(f"   - Test samples: {X_test.shape[0]}")
        
        # Update num_class
        self.xgb_params['num_class'] = len(np.unique(y))
        
        # Train model
        start_time = datetime.now()
        
        model = xgb.XGBClassifier(**self.xgb_params)
        model.fit(
            X_train, y_train,
            eval_set=[(X_test, y_test)],
            verbose=True
        )
        
        training_duration = (datetime.now() - start_time).total_seconds()
        print(f"✅ Training completed in {training_duration:.2f} seconds")
        
        # Evaluate
        y_pred = model.predict(X_test)
        accuracy = accuracy_score(y_test, y_pred)
        
        print(f"\n📊 Model Performance:")
        print(f"   - Accuracy: {accuracy:.4f}")
        print(f"\n{classification_report(y_test, y_pred)}")
        
        # Store metrics
        self.metrics = {
            'accuracy': accuracy,
            'training_samples': X_train.shape[0],
            'test_samples': X_test.shape[0],
            'num_classes': len(np.unique(y)),
            'training_duration_sec': training_duration,
            'model_version': self.model_version
        }
        
        return model
    
    def save_model(self, model: xgb.XGBClassifier, output_dir: str = "./models"):
        """Save model and metadata."""
        os.makedirs(output_dir, exist_ok=True)
        
        model_path = os.path.join(output_dir, f"{self.model_name}_{self.model_version}.pkl")
        vectorizer_path = os.path.join(output_dir, f"vectorizer_{self.model_version}.pkl")
        metadata_path = os.path.join(output_dir, f"metadata_{self.model_version}.json")
        
        # Save model
        with open(model_path, 'wb') as f:
            pickle.dump(model, f)
        print(f"✅ Saved model to {model_path}")
        
        # Save vectorizer
        with open(vectorizer_path, 'wb') as f:
            pickle.dump(self.vectorizer, f)
        print(f"✅ Saved vectorizer to {vectorizer_path}")
        
        # Save metadata
        with open(metadata_path, 'w') as f:
            json.dump(self.metrics, f, indent=2)
        print(f"✅ Saved metadata to {metadata_path}")
        
        return model_path, vectorizer_path, metadata_path
    
    def save_metadata_to_clickhouse(self):
        """Save model metadata to ClickHouse for tracking."""
        try:
            query = """
            INSERT INTO sentinellm.ml_model_metadata
            (model_id, model_name, model_version, trained_at, training_samples, 
             accuracy, precision, recall, f1_score, training_duration_sec, 
             hyperparameters, is_active)
            VALUES
            """
            
            data = [(
                f"{self.model_name}_{self.model_version}",
                self.model_name,
                self.model_version,
                datetime.now(),
                self.metrics['training_samples'],
                self.metrics['accuracy'],
                0.0,  # TODO: Calculate precision
                0.0,  # TODO: Calculate recall
                0.0,  # TODO: Calculate F1
                self.metrics['training_duration_sec'],
                json.dumps(self.xgb_params),
                1
            )]
            
            self.client.execute(query, data)
            print(f"✅ Saved model metadata to ClickHouse")
        
        except Exception as e:
            print(f"⚠️  Failed to save metadata to ClickHouse: {e}")
    
    def run_full_pipeline(self):
        """Run the complete training pipeline."""
        print("="*80)
        print("🚀 XGBOOST TRAINING PIPELINE - CLICKHOUSE EDITION")
        print("="*80)
        
        # Connect to ClickHouse
        if not self.connect_clickhouse():
            return
        
        # Fetch data
        df = self.fetch_training_data()
        if df.empty:
            print("❌ No training data available")
            return
        
        # Balance dataset
        df_balanced = self.balance_dataset(df)
        if df_balanced.empty:
            print("❌ No data after balancing")
            return
        
        # Engineer features
        X, y = self.engineer_features(df_balanced)
        
        # Train model
        model = self.train_model(X, y)
        
        # Save model
        model_path, vectorizer_path, metadata_path = self.save_model(model)
        
        # Save metadata to ClickHouse
        self.save_metadata_to_clickhouse()
        
        print("\n" + "="*80)
        print("✅ TRAINING PIPELINE COMPLETED SUCCESSFULLY!")
        print("="*80)
        print(f"Model: {model_path}")
        print(f"Vectorizer: {vectorizer_path}")
        print(f"Metadata: {metadata_path}")
        print(f"Accuracy: {self.metrics['accuracy']:.4f}")
        print("="*80)

if __name__ == "__main__":
    trainer = ClickHouseXGBoostTrainer()
    trainer.run_full_pipeline()
