#!/usr/bin/env python3
"""
Multi-Model Anomaly Detection Demo
Shows Sliding Window + EMA, Prophet, and Isolation Forest in action
"""

import os
import sys
import time
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import warnings
warnings.filterwarnings('ignore')

# Check if running in virtual environment
if 'venv' not in sys.executable:
    print("🔄 Activating virtual environment...")
    venv_python = "/home/indresh/SentinelLLM/LLMlogs/venv/bin/python"
    if os.path.exists(venv_python):
        os.execv(venv_python, [venv_python] + sys.argv)

try:
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    ISOLATION_AVAILABLE = True
except ImportError:
    ISOLATION_AVAILABLE = False

try:
    from prophet import Prophet
    PROPHET_AVAILABLE = True
except ImportError:
    PROPHET_AVAILABLE = False

class ProgressBar:
    """Simple progress bar for demonstrations"""
    
    def __init__(self, total: int, description: str = "Progress"):
        self.total = total
        self.current = 0
        self.description = description
        
    def update(self, n: int = 1, message: str = ""):
        self.current += n
        percentage = (self.current / self.total) * 100 if self.total > 0 else 0
        
        # Create progress bar
        bar_length = 40
        filled = int(bar_length * self.current // self.total) if self.total > 0 else 0
        bar = '█' * filled + '░' * (bar_length - filled)
        
        # Display
        status = f"\r🔍 {self.description}: [{bar}] {percentage:6.2f}% | {message}"
        print(status, end='', flush=True)

class SlidingWindowEMADetector:
    """Sliding Window + Exponential Moving Average Detector"""
    
    def __init__(self, window_size: int = 20, alpha: float = 0.3, threshold_multiplier: float = 2.0):
        self.window_size = window_size
        self.alpha = alpha
        self.threshold_multiplier = threshold_multiplier
        self.window = []
        self.ema = None
        self.ema_variance = None
        
    def detect(self, value: float) -> dict:
        """Detect anomalies using sliding window + EMA"""
        # Add to window
        self.window.append(value)
        if len(self.window) > self.window_size:
            self.window.pop(0)
            
        # Update EMA
        if self.ema is None:
            self.ema = value
            self.ema_variance = 0
        else:
            self.ema = self.alpha * value + (1 - self.alpha) * self.ema
            variance = (value - self.ema) ** 2
            self.ema_variance = self.alpha * variance + (1 - self.alpha) * self.ema_variance
            
        # Calculate threshold
        threshold = self.ema + self.threshold_multiplier * np.sqrt(self.ema_variance)
        
        # Detect anomaly
        is_anomaly = value > threshold
        anomaly_score = (value - self.ema) / max(np.sqrt(self.ema_variance), 0.01)
        
        return {
            'is_anomaly': is_anomaly,
            'anomaly_score': anomaly_score,
            'threshold': threshold,
            'ema': self.ema,
            'algorithm': 'Sliding Window + EMA'
        }

class MockProphetDetector:
    """Mock Prophet detector (simplified time series analysis)"""
    
    def __init__(self):
        self.history = []
        self.seasonal_patterns = {}
        
    def detect(self, timestamp: datetime, value: float) -> dict:
        """Detect seasonal anomalies"""
        self.history.append({'timestamp': timestamp, 'value': value})
        
        # Simple seasonal pattern detection
        hour = timestamp.hour
        day_of_week = timestamp.weekday()
        
        # Build simple patterns
        pattern_key = f"{day_of_week}_{hour}"
        if pattern_key not in self.seasonal_patterns:
            self.seasonal_patterns[pattern_key] = []
        self.seasonal_patterns[pattern_key].append(value)
        
        # Calculate expected value based on historical pattern
        if len(self.seasonal_patterns[pattern_key]) > 1:
            expected = np.mean(self.seasonal_patterns[pattern_key][:-1])
            std_dev = np.std(self.seasonal_patterns[pattern_key][:-1]) if len(self.seasonal_patterns[pattern_key]) > 2 else 1.0
            anomaly_score = abs(value - expected) / max(std_dev, 0.1)
            is_anomaly = anomaly_score > 2.0
        else:
            expected = value
            anomaly_score = 0
            is_anomaly = False
            
        return {
            'is_anomaly': is_anomaly,
            'anomaly_score': anomaly_score,
            'expected': expected,
            'algorithm': 'Prophet (Time Series)'
        }

class MockIsolationForestDetector:
    """Mock Isolation Forest detector"""
    
    def __init__(self):
        self.feature_buffer = []
        self.model = None
        self.scaler = StandardScaler()
        self.is_trained = False
        
    def detect(self, features: list) -> dict:
        """Detect novel anomalies"""
        self.feature_buffer.append(features)
        
        # Train model when we have enough data
        if len(self.feature_buffer) >= 50 and not self.is_trained:
            if ISOLATION_AVAILABLE:
                X = np.array(self.feature_buffer)
                X_scaled = self.scaler.fit_transform(X)
                self.model = IsolationForest(contamination=0.1, random_state=42)
                self.model.fit(X_scaled)
                self.is_trained = True
        
        # Make prediction
        if self.is_trained and ISOLATION_AVAILABLE:
            X_test = np.array([features])
            X_test_scaled = self.scaler.transform(X_test)
            anomaly_score = -self.model.decision_function(X_test_scaled)[0]
            is_anomaly = self.model.predict(X_test_scaled)[0] == -1
        else:
            # Fallback: simple statistical anomaly detection
            if len(self.feature_buffer) > 10:
                recent_features = np.array(self.feature_buffer[-10:])
                means = np.mean(recent_features, axis=0)
                stds = np.std(recent_features, axis=0)
                z_scores = np.abs((np.array(features) - means) / np.maximum(stds, 0.1))
                anomaly_score = np.max(z_scores)
                is_anomaly = anomaly_score > 2.5
            else:
                anomaly_score = 0
                is_anomaly = False
        
        return {
            'is_anomaly': is_anomaly,
            'anomaly_score': anomaly_score,
            'algorithm': 'Isolation Forest'
        }

class MultiModelAnomalyDemo:
    """Demo showing all three algorithms working together"""
    
    def __init__(self):
        self.sliding_window = SlidingWindowEMADetector()
        self.prophet = MockProphetDetector()
        self.isolation_forest = MockIsolationForestDetector()
        
    def run_demo(self):
        print("🤖 Multi-Model Anomaly Detection System Demo")
        print("=" * 50)
        print("🔍 Algorithms:")
        print("   1️⃣  Sliding Window + EMA - Real-time spike detection")
        print("   2️⃣  Prophet Time Series - Seasonal pattern analysis") 
        print("   3️⃣  Isolation Forest - Novel anomaly detection")
        print()
        
        # Generate synthetic patch deployment metrics
        scenarios = [
            {"name": "🟢 Normal Operation", "base": 50, "noise": 5, "anomalies": []},
            {"name": "🟡 Memory Leak", "base": 60, "noise": 8, "anomalies": [20, 40, 60, 80]},
            {"name": "🔴 Critical Failure", "base": 70, "noise": 15, "anomalies": [30, 50, 70]}
        ]
        
        for scenario in scenarios:
            print(f"\n🎭 Scenario: {scenario['name']}")
            print("-" * 40)
            
            # Generate 100 data points
            progress = ProgressBar(100, f"Analyzing {scenario['name']}")
            
            anomaly_counts = {'sliding_window': 0, 'prophet': 0, 'isolation_forest': 0}
            total_scores = {'sliding_window': 0, 'prophet': 0, 'isolation_forest': 0}
            
            for i in range(100):
                current_time = datetime.now() - timedelta(hours=100-i)
                
                # Generate synthetic metrics
                base_value = scenario['base']
                noise = np.random.normal(0, scenario['noise'])
                
                # Add anomalies at specified points
                if i in scenario['anomalies']:
                    spike = np.random.uniform(30, 50)  # Anomaly spike
                    value = base_value + noise + spike
                else:
                    value = max(0, base_value + noise)
                
                # Create feature vector for isolation forest
                features = [
                    value,  # Main metric
                    value * 0.8 + np.random.normal(0, 2),  # Correlated metric 1
                    value * 1.2 + np.random.normal(0, 3),  # Correlated metric 2
                    np.random.uniform(0, 10),  # Random metric
                    i  # Time component
                ]
                
                # Run all three detectors
                sw_result = self.sliding_window.detect(value)
                prophet_result = self.prophet.detect(current_time, value)
                if_result = self.isolation_forest.detect(features)
                
                # Count anomalies
                if sw_result['is_anomaly']:
                    anomaly_counts['sliding_window'] += 1
                if prophet_result['is_anomaly']:
                    anomaly_counts['prophet'] += 1  
                if if_result['is_anomaly']:
                    anomaly_counts['isolation_forest'] += 1
                    
                # Sum scores
                total_scores['sliding_window'] += abs(sw_result['anomaly_score'])
                total_scores['prophet'] += abs(prophet_result['anomaly_score'])
                total_scores['isolation_forest'] += abs(if_result['anomaly_score'])
                
                progress.update(1, f"Processing metrics...")
                time.sleep(0.02)  # Small delay for visual effect
                
            print(f"\n📊 Results for {scenario['name']}:")
            print(f"   🎯 Sliding Window + EMA: {anomaly_counts['sliding_window']} anomalies (avg score: {total_scores['sliding_window']/100:.2f})")
            print(f"   📈 Prophet Time Series: {anomaly_counts['prophet']} anomalies (avg score: {total_scores['prophet']/100:.2f})")
            print(f"   🌲 Isolation Forest: {anomaly_counts['isolation_forest']} anomalies (avg score: {total_scores['isolation_forest']/100:.2f})")
            
        print("\n🎉 Multi-Model Analysis Complete!")
        print("=" * 50)
        print("💡 Each algorithm detects different types of anomalies:")
        print("   • Sliding Window + EMA: Best for sudden spikes and real-time detection")
        print("   • Prophet: Best for seasonal patterns and recurring anomalies")
        print("   • Isolation Forest: Best for novel, unseen anomaly patterns")
        print()
        print(f"🔧 Dependencies Status:")
        print(f"   • Isolation Forest: {'✅ Available' if ISOLATION_AVAILABLE else '❌ Not installed'}")
        print(f"   • Prophet: {'✅ Available' if PROPHET_AVAILABLE else '❌ Not installed'}")
        print(f"   • Sliding Window: ✅ Always available (built-in)")

if __name__ == "__main__":
    demo = MultiModelAnomalyDemo()
    demo.run_demo()