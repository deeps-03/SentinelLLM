#!/usr/bin/env python3
"""
ClickHouse Analytics Examples
Advanced analytics queries for log analysis using ClickHouse
"""

import os
from clickhouse_driver import Client
from dotenv import load_dotenv
import pandas as pd
from datetime import datetime, timedelta

load_dotenv()

# Configuration
CLICKHOUSE_HOST = os.getenv('CLICKHOUSE_HOST', 'localhost')
CLICKHOUSE_PORT = int(os.getenv('CLICKHOUSE_PORT', '9000'))
CLICKHOUSE_DATABASE = os.getenv('CLICKHOUSE_DATABASE', 'sentinel_logs')


class ClickHouseAnalytics:
    """Advanced analytics queries for ClickHouse"""
    
    def __init__(self):
        self.client = Client(
            host=CLICKHOUSE_HOST,
            port=CLICKHOUSE_PORT,
            database=CLICKHOUSE_DATABASE
        )
        print(f"✅ Connected to ClickHouse at {CLICKHOUSE_HOST}")
    
    def incident_trend_analysis(self, days: int = 7):
        """Analyze incident trends over time"""
        print(f"\n📊 Incident Trend Analysis (Last {days} days)")
        print("=" * 60)
        
        query = f'''
        SELECT 
            toStartOfHour(timestamp) as hour,
            classification,
            count() as count,
            avg(confidence) as avg_confidence
        FROM logs
        WHERE timestamp >= now() - INTERVAL {days} DAY
        GROUP BY hour, classification
        ORDER BY hour DESC, count DESC
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=['hour', 'classification', 'count', 'avg_confidence'])
        
        print(df.head(20))
        return df
    
    def top_error_patterns(self, days: int = 30, limit: int = 20):
        """Find most common error patterns"""
        print(f"\n🔥 Top {limit} Error Patterns (Last {days} days)")
        print("=" * 60)
        
        query = f'''
        SELECT 
            substring(message, 1, 100) as pattern,
            count() as frequency,
            any(suggestions) as suggested_fix,
            avg(confidence) as avg_confidence,
            groupArray(DISTINCT source) as sources
        FROM logs
        WHERE classification = 'incident'
            AND timestamp >= now() - INTERVAL {days} DAY
        GROUP BY pattern
        ORDER BY frequency DESC
        LIMIT {limit}
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=['pattern', 'frequency', 'suggested_fix', 'avg_confidence', 'sources'])
        
        for idx, row in df.iterrows():
            print(f"\n{idx + 1}. Pattern: {row['pattern']}")
            print(f"   Frequency: {row['frequency']}")
            print(f"   Confidence: {row['avg_confidence']:.3f}")
            print(f"   Sources: {row['sources']}")
            if row['suggested_fix']:
                print(f"   Fix: {row['suggested_fix'][:100]}...")
        
        return df
    
    def service_health_dashboard(self, hours: int = 24):
        """Service health correlation analysis"""
        print(f"\n💊 Service Health Dashboard (Last {hours} hours)")
        print("=" * 60)
        
        query = f'''
        SELECT 
            source,
            count() as total_logs,
            countIf(classification = 'incident') as incidents,
            countIf(classification = 'preventive_action') as warnings,
            countIf(classification = 'normal') as normal,
            incidents * 100.0 / total_logs as incident_rate,
            warnings * 100.0 / total_logs as warning_rate,
            avg(confidence) as avg_confidence
        FROM logs
        WHERE timestamp >= now() - INTERVAL {hours} HOUR
        GROUP BY source
        ORDER BY incident_rate DESC
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'source', 'total_logs', 'incidents', 'warnings', 'normal',
            'incident_rate', 'warning_rate', 'avg_confidence'
        ])
        
        print(df.to_string(index=False))
        return df
    
    def hourly_pattern_analysis(self):
        """Analyze log patterns by hour of day"""
        print(f"\n⏰ Hourly Pattern Analysis")
        print("=" * 60)
        
        query = '''
        SELECT 
            toHour(timestamp) as hour_of_day,
            classification,
            count() as log_count,
            avg(confidence) as avg_confidence
        FROM logs
        WHERE timestamp >= now() - INTERVAL 7 DAY
        GROUP BY hour_of_day, classification
        ORDER BY hour_of_day, log_count DESC
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=['hour_of_day', 'classification', 'log_count', 'avg_confidence'])
        
        # Pivot for better visualization
        pivot = df.pivot_table(
            values='log_count',
            index='hour_of_day',
            columns='classification',
            fill_value=0
        )
        
        print(pivot)
        return df
    
    def anomaly_severity_analysis(self, days: int = 7):
        """Analyze anomaly severity distribution"""
        print(f"\n⚠️  Anomaly Severity Analysis (Last {days} days)")
        print("=" * 60)
        
        query = f'''
        SELECT 
            severity,
            anomaly_type,
            count() as occurrences,
            avg(score) as avg_score,
            max(score) as max_score,
            min(timestamp) as first_occurrence,
            max(timestamp) as last_occurrence
        FROM anomalies
        WHERE timestamp >= now() - INTERVAL {days} DAY
        GROUP BY severity, anomaly_type
        ORDER BY severity, occurrences DESC
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'severity', 'anomaly_type', 'occurrences', 'avg_score',
            'max_score', 'first_occurrence', 'last_occurrence'
        ])
        
        print(df.to_string(index=False))
        return df
    
    def log_volume_statistics(self):
        """Compute log volume statistics"""
        print(f"\n📈 Log Volume Statistics")
        print("=" * 60)
        
        query = '''
        SELECT 
            toDate(timestamp) as date,
            count() as total_logs,
            uniq(source) as unique_sources,
            avg(confidence) as avg_confidence
        FROM logs
        WHERE timestamp >= now() - INTERVAL 30 DAY
        GROUP BY date
        ORDER BY date DESC
        LIMIT 30
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=['date', 'total_logs', 'unique_sources', 'avg_confidence'])
        
        print(df.to_string(index=False))
        print(f"\nTotal logs in period: {df['total_logs'].sum():,}")
        print(f"Average daily logs: {df['total_logs'].mean():,.0f}")
        print(f"Max daily logs: {df['total_logs'].max():,}")
        
        return df
    
    def classification_accuracy_trend(self, days: int = 30):
        """Track classification confidence over time"""
        print(f"\n🎯 Classification Confidence Trend (Last {days} days)")
        print("=" * 60)
        
        query = f'''
        SELECT 
            toDate(timestamp) as date,
            classification,
            avg(confidence) as avg_confidence,
            quantile(0.5)(confidence) as median_confidence,
            min(confidence) as min_confidence,
            max(confidence) as max_confidence,
            count() as sample_count
        FROM logs
        WHERE timestamp >= now() - INTERVAL {days} DAY
            AND confidence > 0
        GROUP BY date, classification
        ORDER BY date DESC, classification
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'date', 'classification', 'avg_confidence', 'median_confidence',
            'min_confidence', 'max_confidence', 'sample_count'
        ])
        
        print(df.head(20).to_string(index=False))
        return df
    
    def source_comparison_analysis(self, days: int = 7):
        """Compare log characteristics across sources"""
        print(f"\n🔍 Source Comparison Analysis (Last {days} days)")
        print("=" * 60)
        
        query = f'''
        SELECT 
            source,
            count() as total_logs,
            countIf(classification = 'incident') as incidents,
            countIf(classification = 'preventive_action') as warnings,
            avg(confidence) as avg_confidence,
            uniq(toHour(timestamp)) as active_hours,
            min(timestamp) as first_log,
            max(timestamp) as last_log
        FROM logs
        WHERE timestamp >= now() - INTERVAL {days} DAY
        GROUP BY source
        ORDER BY total_logs DESC
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'source', 'total_logs', 'incidents', 'warnings',
            'avg_confidence', 'active_hours', 'first_log', 'last_log'
        ])
        
        print(df.to_string(index=False))
        return df
    
    def time_to_incident_analysis(self):
        """Analyze time between incidents by source"""
        print(f"\n⏱️  Time Between Incidents Analysis")
        print("=" * 60)
        
        query = '''
        WITH incident_times AS (
            SELECT 
                source,
                timestamp,
                lagInFrame(timestamp) OVER (PARTITION BY source ORDER BY timestamp) as prev_timestamp
            FROM logs
            WHERE classification = 'incident'
                AND timestamp >= now() - INTERVAL 7 DAY
        )
        SELECT 
            source,
            avg(timestamp - prev_timestamp) / 60 as avg_minutes_between,
            min(timestamp - prev_timestamp) / 60 as min_minutes_between,
            max(timestamp - prev_timestamp) / 60 as max_minutes_between,
            count() as incident_count
        FROM incident_times
        WHERE prev_timestamp != 0
        GROUP BY source
        ORDER BY avg_minutes_between ASC
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'source', 'avg_minutes_between', 'min_minutes_between',
            'max_minutes_between', 'incident_count'
        ])
        
        print(df.to_string(index=False))
        return df
    
    def suggestion_effectiveness_analysis(self, days: int = 30):
        """Analyze which suggestions are most common"""
        print(f"\n💡 Suggestion Effectiveness Analysis (Last {days} days)")
        print("=" * 60)
        
        query = f'''
        SELECT 
            substring(suggestions, 1, 100) as suggestion,
            count() as times_suggested,
            classification,
            groupArray(DISTINCT source) as affected_sources
        FROM logs
        WHERE suggestions != ''
            AND timestamp >= now() - INTERVAL {days} DAY
        GROUP BY suggestion, classification
        HAVING times_suggested > 5
        ORDER BY times_suggested DESC
        LIMIT 20
        '''
        
        results = self.client.execute(query)
        df = pd.DataFrame(results, columns=[
            'suggestion', 'times_suggested', 'classification', 'affected_sources'
        ])
        
        for idx, row in df.iterrows():
            print(f"\n{idx + 1}. {row['suggestion']}")
            print(f"   Times suggested: {row['times_suggested']}")
            print(f"   Classification: {row['classification']}")
            print(f"   Affected sources: {row['affected_sources']}")
        
        return df


def main():
    """Run all analytics examples"""
    print("🚀 ClickHouse Analytics Dashboard")
    print("=" * 60)
    
    analytics = ClickHouseAnalytics()
    
    # Run all analytics
    analytics.incident_trend_analysis(days=7)
    analytics.top_error_patterns(days=30, limit=10)
    analytics.service_health_dashboard(hours=24)
    analytics.hourly_pattern_analysis()
    analytics.anomaly_severity_analysis(days=7)
    analytics.log_volume_statistics()
    analytics.classification_accuracy_trend(days=30)
    analytics.source_comparison_analysis(days=7)
    analytics.time_to_incident_analysis()
    analytics.suggestion_effectiveness_analysis(days=30)
    
    print("\n✅ Analytics completed successfully!")


if __name__ == "__main__":
    main()
