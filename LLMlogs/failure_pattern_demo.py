#!/usr/bin/env python3
"""
Realistic Anomaly Generation Demo
Shows how different system failures generate specific log patterns and metrics
"""

import os
import sys
import time
import numpy as np
import pandas as pd
import json
from datetime import datetime, timedelta
import random
from typing import Dict, List, Tuple

# Check if running in virtual environment
if 'venv' not in sys.executable:
    print("🔄 Activating virtual environment...")
    venv_python = "/home/indresh/SentinelLLM/LLMlogs/venv/bin/python"
    if os.path.exists(venv_python):
        os.execv(venv_python, [venv_python] + sys.argv)

class SystemFailureSimulator:
    """
    Simulates realistic system failures and their corresponding log patterns
    """
    
    def __init__(self):
        self.system_baseline = {
            'cpu_usage': 15.0,      # Normal CPU: ~15%
            'memory_usage': 45.0,   # Normal Memory: ~45%
            'disk_io': 20.0,        # Normal Disk I/O: ~20 MB/s
            'network_io': 10.0,     # Normal Network: ~10 MB/s
            'error_rate': 0.1,      # Normal Error Rate: ~0.1%
            'response_time': 150.0, # Normal Response: ~150ms
            'request_count': 1000   # Normal Requests: ~1000/min
        }
        
        # Log message templates for different scenarios
        self.log_templates = {
            'normal': [
                "INFO: Request processed successfully in {response_time}ms",
                "DEBUG: Memory usage at {memory_usage}%",
                "INFO: CPU utilization: {cpu_usage}%",
                "DEBUG: Database connection established",
                "INFO: Cache hit rate: 85%",
                "DEBUG: Background task completed"
            ],
            'memory_leak': [
                "WARNING: Memory usage increasing: {memory_usage}%",
                "ERROR: OutOfMemoryException in thread pool",
                "WARNING: GC pressure detected, heap size: {memory_mb}MB",
                "ERROR: Failed to allocate memory for request buffer",
                "WARNING: Memory usage above threshold: {memory_usage}%",
                "CRITICAL: System approaching memory limit"
            ],
            'high_cpu': [
                "WARNING: High CPU usage detected: {cpu_usage}%",
                "ERROR: Thread contention in processing queue",
                "WARNING: CPU throttling enabled due to high load",
                "ERROR: Deadlock detected in concurrent operations",
                "CRITICAL: CPU usage above 90%: {cpu_usage}%",
                "WARNING: Process scheduling delays observed"
            ],
            'critical_failure': [
                "CRITICAL: Service unresponsive, timeout after {response_time}ms",
                "ERROR: Database connection pool exhausted",
                "CRITICAL: Cascade failure in microservices",
                "ERROR: Circuit breaker OPEN for service endpoint",
                "CRITICAL: System health check failed",
                "ERROR: Exception in main application thread"
            ],
            'disk_issues': [
                "WARNING: Disk I/O latency high: {disk_latency}ms",
                "ERROR: Disk space critically low: {disk_free}GB remaining",
                "CRITICAL: I/O errors detected on primary disk",
                "WARNING: Database slow query detected",
                "ERROR: Failed to write to log file: disk full"
            ],
            'network_issues': [
                "WARNING: Network latency spike: {network_latency}ms",
                "ERROR: Connection timeout to external service",
                "WARNING: Packet loss detected: {packet_loss}%",
                "ERROR: Load balancer health check failed",
                "CRITICAL: Network interface down"
            ]
        }

    def generate_normal_operation(self, duration_minutes: int = 60) -> Tuple[List[Dict], List[str]]:
        """Generate normal system operation metrics and logs"""
        metrics = []
        logs = []
        
        print("🟢 Generating Normal Operation Pattern...")
        print("   • CPU: 10-25% (stable)")
        print("   • Memory: 40-55% (stable)")  
        print("   • Error Rate: <0.5%")
        print("   • Response Time: 100-200ms")
        
        for minute in range(duration_minutes):
            timestamp = datetime.now() - timedelta(minutes=duration_minutes-minute)
            
            # Normal variations
            cpu = self.system_baseline['cpu_usage'] + np.random.normal(0, 3)
            memory = self.system_baseline['memory_usage'] + np.random.normal(0, 2)
            disk_io = self.system_baseline['disk_io'] + np.random.normal(0, 3)
            network_io = self.system_baseline['network_io'] + np.random.normal(0, 2)
            error_rate = max(0, self.system_baseline['error_rate'] + np.random.normal(0, 0.05))
            response_time = self.system_baseline['response_time'] + np.random.normal(0, 20)
            request_count = self.system_baseline['request_count'] + np.random.normal(0, 100)
            
            # Ensure realistic bounds
            cpu = max(5, min(30, cpu))
            memory = max(35, min(60, memory))
            response_time = max(80, min(250, response_time))
            
            metric = {
                'timestamp': timestamp,
                'cpu_usage': cpu,
                'memory_usage': memory,
                'disk_io': disk_io,
                'network_io': network_io,
                'error_rate': error_rate,
                'response_time': response_time,
                'request_count': request_count
            }
            metrics.append(metric)
            
            # Generate normal logs (fewer logs during normal operation)
            if minute % 5 == 0:  # Every 5 minutes
                log_template = random.choice(self.log_templates['normal'])
                log_message = f"{timestamp.strftime('%Y-%m-%d %H:%M:%S')} {log_template.format(**metric)}"
                logs.append(log_message)
        
        return metrics, logs

    def generate_memory_leak(self, duration_minutes: int = 90) -> Tuple[List[Dict], List[str]]:
        """Generate memory leak pattern - gradual increase over time"""
        metrics = []
        logs = []
        
        print("🟡 Generating Memory Leak Pattern...")
        print("   • Memory: Starts at 45%, grows to 95%+ (gradual leak)")
        print("   • CPU: Increases due to GC pressure")
        print("   • Response Time: Degrades as memory fills")
        print("   • Error Rate: Increases as system struggles")
        
        leak_rate = 0.8  # Memory increases by ~0.8% per minute
        base_memory = self.system_baseline['memory_usage']
        
        for minute in range(duration_minutes):
            timestamp = datetime.now() - timedelta(minutes=duration_minutes-minute)
            
            # Memory leak progression
            leaked_memory = base_memory + (leak_rate * minute)
            memory_pressure = min(leaked_memory / 90.0, 1.0)  # Pressure factor
            
            # Memory affects other metrics
            cpu = self.system_baseline['cpu_usage'] + (memory_pressure * 30) + np.random.normal(0, 3)
            memory = leaked_memory + np.random.normal(0, 2)
            disk_io = self.system_baseline['disk_io'] + (memory_pressure * 15) + np.random.normal(0, 3)
            response_time = self.system_baseline['response_time'] + (memory_pressure * 200) + np.random.normal(0, 30)
            error_rate = self.system_baseline['error_rate'] + (memory_pressure * 2.0) + np.random.normal(0, 0.1)
            request_count = self.system_baseline['request_count'] * (1 - memory_pressure * 0.3) + np.random.normal(0, 50)
            
            # Bounds
            cpu = max(10, min(95, cpu))
            memory = max(40, min(98, memory))
            response_time = max(100, response_time)
            error_rate = max(0, error_rate)
            
            metric = {
                'timestamp': timestamp,
                'cpu_usage': cpu,
                'memory_usage': memory,
                'disk_io': disk_io,
                'network_io': self.system_baseline['network_io'] + np.random.normal(0, 2),
                'error_rate': error_rate,
                'response_time': response_time,
                'request_count': request_count,
                'memory_mb': int(memory * 40)  # Assume 4GB total RAM
            }
            metrics.append(metric)
            
            # Generate memory leak logs (more frequent as leak progresses)
            if minute % max(1, 10 - int(memory_pressure * 8)) == 0:
                log_template = random.choice(self.log_templates['memory_leak'])
                log_message = f"{timestamp.strftime('%Y-%m-%d %H:%M:%S')} {log_template.format(**metric)}"
                logs.append(log_message)
        
        return metrics, logs

    def generate_high_cpu_scenario(self, duration_minutes: int = 45) -> Tuple[List[Dict], List[str]]:
        """Generate high CPU usage scenario - sudden spikes and sustained load"""
        metrics = []
        logs = []
        
        print("🔥 Generating High CPU Usage Pattern...")
        print("   • CPU: Sudden spikes to 80-95%")
        print("   • Memory: Slight increase due to process queues")
        print("   • Response Time: Significant degradation")
        print("   • Thread contention and deadlocks")
        
        # Define CPU spike periods
        spike_periods = [
            (10, 20),   # Spike from minute 10-20
            (25, 35),   # Another spike from 25-35
            (40, 45)    # Final spike from 40-45
        ]
        
        for minute in range(duration_minutes):
            timestamp = datetime.now() - timedelta(minutes=duration_minutes-minute)
            
            # Check if we're in a spike period
            in_spike = any(start <= minute <= end for start, end in spike_periods)
            
            if in_spike:
                # High CPU period
                cpu = 80 + np.random.uniform(0, 15)  # 80-95%
                cpu_multiplier = cpu / self.system_baseline['cpu_usage']
                
                # CPU affects other metrics
                response_time = self.system_baseline['response_time'] * cpu_multiplier + np.random.normal(0, 50)
                memory = self.system_baseline['memory_usage'] + (cpu_multiplier * 10) + np.random.normal(0, 3)
                error_rate = self.system_baseline['error_rate'] * cpu_multiplier + np.random.normal(0, 0.2)
                request_count = self.system_baseline['request_count'] * (0.6) + np.random.normal(0, 100)
            else:
                # Normal or recovery period
                cpu = self.system_baseline['cpu_usage'] + np.random.normal(0, 5)
                response_time = self.system_baseline['response_time'] + np.random.normal(0, 30)
                memory = self.system_baseline['memory_usage'] + np.random.normal(0, 3)
                error_rate = self.system_baseline['error_rate'] + np.random.normal(0, 0.05)
                request_count = self.system_baseline['request_count'] + np.random.normal(0, 50)
            
            # Bounds
            cpu = max(5, min(98, cpu))
            response_time = max(80, response_time)
            error_rate = max(0, error_rate)
            
            metric = {
                'timestamp': timestamp,
                'cpu_usage': cpu,
                'memory_usage': memory,
                'disk_io': self.system_baseline['disk_io'] + np.random.normal(0, 5),
                'network_io': self.system_baseline['network_io'] + np.random.normal(0, 3),
                'error_rate': error_rate,
                'response_time': response_time,
                'request_count': request_count
            }
            metrics.append(metric)
            
            # Generate CPU-related logs (more during spikes)
            if in_spike and minute % 2 == 0:  # Every 2 minutes during spikes
                log_template = random.choice(self.log_templates['high_cpu'])
                log_message = f"{timestamp.strftime('%Y-%m-%d %H:%M:%S')} {log_template.format(**metric)}"
                logs.append(log_message)
        
        return metrics, logs

    def generate_critical_failure(self, duration_minutes: int = 30) -> Tuple[List[Dict], List[str]]:
        """Generate critical system failure - cascade of problems"""
        metrics = []
        logs = []
        
        print("🔴 Generating Critical System Failure...")
        print("   • Multiple systems failing simultaneously")
        print("   • Response times spike dramatically")
        print("   • Error rates reach critical levels")
        print("   • System becomes unresponsive")
        
        failure_start = 10  # Failure starts at minute 10
        
        for minute in range(duration_minutes):
            timestamp = datetime.now() - timedelta(minutes=duration_minutes-minute)
            
            if minute < failure_start:
                # Normal operation before failure
                cpu = self.system_baseline['cpu_usage'] + np.random.normal(0, 3)
                memory = self.system_baseline['memory_usage'] + np.random.normal(0, 2)
                response_time = self.system_baseline['response_time'] + np.random.normal(0, 20)
                error_rate = self.system_baseline['error_rate'] + np.random.normal(0, 0.05)
                request_count = self.system_baseline['request_count'] + np.random.normal(0, 50)
            else:
                # Critical failure period
                failure_intensity = (minute - failure_start) / (duration_minutes - failure_start)
                
                # Everything goes wrong
                cpu = 90 + np.random.uniform(0, 8)  # CPU maxed out
                memory = 80 + failure_intensity * 15 + np.random.normal(0, 3)  # Memory climbing
                response_time = 1000 + failure_intensity * 4000 + np.random.uniform(0, 1000)  # Terrible response times
                error_rate = 5 + failure_intensity * 20 + np.random.normal(0, 2)  # High error rate
                request_count = self.system_baseline['request_count'] * (0.2 - failure_intensity * 0.15)  # Requests dropping
                
                # Add some chaos - random spikes
                if random.random() < 0.3:
                    response_time += np.random.uniform(2000, 8000)
                
            # Bounds
            cpu = max(5, min(100, cpu))
            memory = max(35, min(98, memory))
            response_time = max(80, response_time)
            error_rate = max(0, min(50, error_rate))
            request_count = max(0, request_count)
            
            metric = {
                'timestamp': timestamp,
                'cpu_usage': cpu,
                'memory_usage': memory,
                'disk_io': self.system_baseline['disk_io'] + np.random.normal(0, 10),
                'network_io': self.system_baseline['network_io'] + np.random.normal(0, 5),
                'error_rate': error_rate,
                'response_time': response_time,
                'request_count': request_count
            }
            metrics.append(metric)
            
            # Generate critical failure logs (very frequent during failure)
            if minute >= failure_start:
                # Multiple log entries per minute during critical failure
                for _ in range(random.randint(2, 5)):
                    log_template = random.choice(self.log_templates['critical_failure'])
                    log_message = f"{timestamp.strftime('%Y-%m-%d %H:%M:%S')} {log_template.format(**metric)}"
                    logs.append(log_message)
                    
                    # Add some disk/network specific issues
                    if random.random() < 0.3:
                        disk_template = random.choice(self.log_templates['disk_issues'])
                        disk_metric = {**metric, 'disk_latency': random.randint(200, 2000), 'disk_free': random.randint(1, 5)}
                        log_message = f"{timestamp.strftime('%Y-%m-%d %H:%M:%S')} {disk_template.format(**disk_metric)}"
                        logs.append(log_message)
                        
                    if random.random() < 0.2:
                        network_template = random.choice(self.log_templates['network_issues'])
                        network_metric = {**metric, 'network_latency': random.randint(500, 3000), 'packet_loss': random.randint(5, 25)}
                        log_message = f"{timestamp.strftime('%Y-%m-%d %H:%M:%S')} {network_template.format(**network_metric)}"
                        logs.append(log_message)
        
        return metrics, logs

    def run_demo(self):
        """Run the complete failure simulation demo"""
        print("🎯 System Failure Pattern Generator")
        print("=" * 50)
        print("This shows how different real-world failures generate specific")
        print("metric patterns and log messages that our AI models detect.\n")
        
        scenarios = [
            ("🟢 Normal Operation", self.generate_normal_operation, {'duration_minutes': 30}),
            ("🟡 Memory Leak", self.generate_memory_leak, {'duration_minutes': 45}),
            ("🔥 High CPU Usage", self.generate_high_cpu_scenario, {'duration_minutes': 30}),
            ("🔴 Critical Failure", self.generate_critical_failure, {'duration_minutes': 25})
        ]
        
        all_results = {}
        
        for scenario_name, generator_func, params in scenarios:
            print(f"\n{scenario_name}")
            print("=" * 40)
            
            # Generate the scenario
            metrics, logs = generator_func(**params)
            all_results[scenario_name] = {'metrics': metrics, 'logs': logs}
            
            # Show sample metrics from the scenario
            print("\n📊 Sample Metrics:")
            sample_metrics = metrics[len(metrics)//2:len(metrics)//2+3]  # Middle samples
            for i, metric in enumerate(sample_metrics):
                print(f"   {i+1}. CPU: {metric['cpu_usage']:.1f}% | "
                      f"Memory: {metric['memory_usage']:.1f}% | "
                      f"Response: {metric['response_time']:.0f}ms | "
                      f"Errors: {metric['error_rate']:.2f}%")
            
            # Show sample logs
            print("\n📝 Sample Log Messages:")
            sample_logs = logs[:min(3, len(logs))]
            for i, log in enumerate(sample_logs):
                print(f"   {i+1}. {log}")
            
            print(f"\n📈 Summary:")
            print(f"   • Duration: {params['duration_minutes']} minutes")
            print(f"   • Metric points: {len(metrics)}")
            print(f"   • Log messages: {len(logs)}")
            
            # Calculate some basic stats
            cpu_avg = np.mean([m['cpu_usage'] for m in metrics])
            memory_avg = np.mean([m['memory_usage'] for m in metrics])
            response_avg = np.mean([m['response_time'] for m in metrics])
            error_avg = np.mean([m['error_rate'] for m in metrics])
            
            print(f"   • Avg CPU: {cpu_avg:.1f}%")
            print(f"   • Avg Memory: {memory_avg:.1f}%")
            print(f"   • Avg Response Time: {response_avg:.0f}ms")
            print(f"   • Avg Error Rate: {error_avg:.2f}%")
            
            time.sleep(1)  # Pause between scenarios
        
        print("\n" + "=" * 50)
        print("🎯 How Our AI Models Detect These Patterns:")
        print("=" * 50)
        print("1️⃣  SLIDING WINDOW + EMA:")
        print("   • Detects sudden CPU/memory spikes in real-time")
        print("   • Good for: High CPU scenario, critical failure spikes")
        print("   • Works by: Tracking moving averages and variance")
        
        print("\n2️⃣  PROPHET TIME SERIES:")
        print("   • Detects gradual trends and seasonal patterns")  
        print("   • Good for: Memory leaks (gradual increase)")
        print("   • Works by: Learning normal daily/weekly patterns")
        
        print("\n3️⃣  ISOLATION FOREST:")
        print("   • Detects novel/unusual combinations of metrics")
        print("   • Good for: Critical failures (multiple metrics anomalous)")
        print("   • Works by: Learning normal metric relationships")
        
        print("\n💡 Log Classification (XGBoost):")
        print("   • Analyzes log message content and patterns")
        print("   • Classifies: INFO/WARNING/ERROR/CRITICAL")
        print("   • Trained on: Thousands of real system log messages")
        
        print("\n🔄 How They Work Together:")
        print("   1. Metrics fed to anomaly detectors → Anomaly scores")
        print("   2. Log messages fed to classifier → Severity levels")
        print("   3. Combined analysis → Patch readiness decision")
        print("   4. Real-time alerts → Operations team")

if __name__ == "__main__":
    simulator = SystemFailureSimulator()
    simulator.run_demo()