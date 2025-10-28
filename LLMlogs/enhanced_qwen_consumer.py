"""
Enhanced Log Consumer with ClickHouse Context Injection
========================================================
Integrates RAG (Retrieval-Augmented Generation) with Qwen model.

Flow:
1. Consume log from Kafka
2. Query ClickHouse for similar historical logs
3. Inject context into Qwen prompt
4. Get better prediction with historical knowledge
5. Write to both ClickHouse and VictoriaMetrics
"""

import os
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional
from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import NoBrokersAvailable
from langchain_community.llms import LlamaCpp
from dotenv import load_dotenv

# Import our context injector
from qwen_context_injector import QwenContextInjector

load_dotenv()

class EnhancedQwenConsumer:
    """
    Enhanced log consumer with ClickHouse-powered RAG.
    """
    
    def __init__(self):
        # Kafka configuration
        self.kafka_broker = os.getenv('KAFKA_BROKER', 'kafka:9093')
        self.input_topic = os.getenv('RAW_LOGS_TOPIC', 'raw-logs')
        self.output_topic = os.getenv('CLASSIFIED_LOGS_TOPIC', 'classified-logs')
        
        # Qwen model
        self.model_path = os.getenv('QWEN_MODEL_PATH', './qwen2-1.5b-log-classifier-Q5_K_M.gguf')
        self.llm_model = None
        
        # Context injection
        self.use_rag = os.getenv('USE_RAG', 'true').lower() == 'true'
        self.context_injector = None
        
        # Kafka clients
        self.consumer = None
        self.producer = None
        
        # Stats
        self.processed_count = 0
        self.rag_hits = 0
        self.start_time = time.time()
        
    def initialize_model(self):
        """Initialize Qwen LlamaCpp model."""
        try:
            self.llm_model = LlamaCpp(
                model_path=self.model_path,
                n_ctx=4096,  # Increased for RAG context
                n_gpu_layers=0,
                n_batch=512,
                verbose=False,
            )
            print(f"✅ Qwen model initialized: {self.model_path}")
            return True
        except Exception as e:
            print(f"❌ Failed to initialize Qwen model: {e}")
            return False
    
    def initialize_rag(self):
        """Initialize RAG context injector."""
        if not self.use_rag:
            print("ℹ️  RAG disabled, using basic prompts")
            return False
        
        try:
            self.context_injector = QwenContextInjector()
            if self.context_injector.connect():
                print("✅ RAG context injector initialized")
                return True
            else:
                print("⚠️  RAG initialization failed, using basic prompts")
                return False
        except Exception as e:
            print(f"⚠️  RAG initialization error: {e}, using basic prompts")
            return False
    
    def connect_kafka(self):
        """Connect to Kafka."""
        retries = 0
        max_retries = 20
        
        while retries < max_retries:
            try:
                self.consumer = KafkaConsumer(
                    self.input_topic,
                    bootstrap_servers=self.kafka_broker,
                    group_id='enhanced-qwen-consumer',
                    auto_offset_reset='earliest',
                    value_deserializer=lambda m: json.loads(m.decode('utf-8'))
                )
                
                self.producer = KafkaProducer(
                    bootstrap_servers=self.kafka_broker,
                    value_serializer=lambda v: json.dumps(v).encode('utf-8')
                )
                
                print(f"✅ Connected to Kafka: {self.kafka_broker}")
                return True
            
            except NoBrokersAvailable:
                retries += 1
                print(f"⚠️  Kafka not ready, retrying {retries}/{max_retries}...")
                time.sleep(10)
        
        print("❌ Failed to connect to Kafka")
        return False
    
    def classify_log_basic(self, log_message: str) -> Dict[str, Any]:
        """
        Basic classification without RAG context.
        Fallback when ClickHouse is unavailable.
        """
        prompt = f"""Classify this log message:

Log: {log_message}

Provide classification as JSON:
{{
    "classification": "error|warning|info|critical|anomaly",
    "confidence": 0.0-1.0,
    "severity": "critical|high|medium|low",
    "reasoning": "brief explanation"
}}
"""
        
        try:
            response = self.llm_model(prompt, max_tokens=200)
            # Parse JSON from response
            result = self._parse_llm_response(response)
            return result
        except Exception as e:
            print(f"❌ Basic classification error: {e}")
            return self._default_classification()
    
    def classify_log_with_rag(
        self, 
        log_message: str, 
        source: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Enhanced classification with RAG context from ClickHouse.
        """
        if not self.context_injector:
            return self.classify_log_basic(log_message)
        
        try:
            # Build enriched prompt with historical context
            enriched_prompt = self.context_injector.build_qwen_prompt_with_context(
                log_message=log_message,
                source=source,
                include_patterns=True
            )
            
            # Add JSON output instruction
            enriched_prompt += """

Return your classification as JSON:
{
    "classification": "error|warning|info|critical|anomaly",
    "confidence": 0.0-1.0,
    "severity": "critical|high|medium|low",
    "category": "category name",
    "reasoning": "brief explanation based on historical context"
}
"""
            
            # Get prediction from Qwen
            response = self.llm_model(enriched_prompt, max_tokens=300)
            
            # Parse response
            result = self._parse_llm_response(response)
            result['rag_used'] = True
            self.rag_hits += 1
            
            return result
        
        except Exception as e:
            print(f"⚠️  RAG classification error: {e}, falling back to basic")
            return self.classify_log_basic(log_message)
    
    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        """Parse LLM JSON response."""
        try:
            # Extract JSON from response (handle markdown code blocks)
            if '```json' in response:
                json_str = response.split('```json')[1].split('```')[0].strip()
            elif '```' in response:
                json_str = response.split('```')[1].split('```')[0].strip()
            elif '{' in response:
                start = response.index('{')
                end = response.rindex('}') + 1
                json_str = response[start:end]
            else:
                json_str = response
            
            result = json.loads(json_str)
            
            # Validate required fields
            if 'classification' not in result:
                result['classification'] = 'info'
            if 'confidence' not in result:
                result['confidence'] = 0.5
            if 'severity' not in result:
                result['severity'] = 'medium'
            
            return result
        
        except Exception as e:
            print(f"⚠️  Failed to parse LLM response: {e}")
            return self._default_classification()
    
    def _default_classification(self) -> Dict[str, Any]:
        """Default classification when parsing fails."""
        return {
            'classification': 'info',
            'confidence': 0.3,
            'severity': 'low',
            'reasoning': 'Default classification (parsing failed)',
            'rag_used': False
        }
    
    def process_log(self, log_data: Dict[str, Any]):
        """Process a single log message."""
        try:
            message = log_data.get('message', '')
            source = log_data.get('source', 'unknown')
            timestamp = log_data.get('timestamp', datetime.now().isoformat())
            log_id = log_data.get('log_id', f"log_{int(time.time() * 1000)}")
            
            # Classify with RAG if available
            if self.context_injector:
                classification_result = self.classify_log_with_rag(message, source)
            else:
                classification_result = self.classify_log_basic(message)
            
            # Build output
            output = {
                'timestamp': timestamp,
                'log_id': log_id,
                'message': message,
                'source': source,
                'classification': classification_result['classification'],
                'confidence': classification_result['confidence'],
                'severity': classification_result.get('severity', 'medium'),
                'category': classification_result.get('category', ''),
                'subcategory': classification_result.get('subcategory', ''),
                'reasoning': classification_result.get('reasoning', ''),
                'model_version': 'qwen-1.5b-rag' if classification_result.get('rag_used') else 'qwen-1.5b-basic',
                'is_anomaly': classification_result['classification'] == 'anomaly',
                'anomaly_score': 0.9 if classification_result['classification'] == 'anomaly' else 0.0,
                'features': {},
                'predicted_at': datetime.now().isoformat()
            }
            
            # Send to output topic
            self.producer.send(self.output_topic, value=output)
            self.producer.flush()
            
            self.processed_count += 1
            
            # Log progress
            if self.processed_count % 10 == 0:
                rag_percentage = (self.rag_hits / self.processed_count * 100) if self.processed_count > 0 else 0
                elapsed = time.time() - self.start_time
                rate = self.processed_count / elapsed if elapsed > 0 else 0
                print(f"📊 Processed: {self.processed_count} | "
                      f"RAG: {rag_percentage:.1f}% | "
                      f"Rate: {rate:.2f} logs/sec | "
                      f"Class: {classification_result['classification']} ({classification_result['confidence']:.2f})")
        
        except Exception as e:
            print(f"❌ Error processing log: {e}")
    
    def run(self):
        """Main consumer loop."""
        print("="*80)
        print("🚀 ENHANCED QWEN CONSUMER WITH RAG")
        print("="*80)
        print(f"Input Topic: {self.input_topic}")
        print(f"Output Topic: {self.output_topic}")
        print(f"RAG Enabled: {self.use_rag}")
        print("="*80)
        
        # Initialize components
        if not self.initialize_model():
            return
        
        self.initialize_rag()
        
        if not self.connect_kafka():
            return
        
        print("\n✅ All systems ready. Consuming logs...\n")
        
        # Main loop
        try:
            for message in self.consumer:
                self.process_log(message.value)
        
        except KeyboardInterrupt:
            print("\n⚠️  Shutting down...")
        
        finally:
            if self.consumer:
                self.consumer.close()
            if self.producer:
                self.producer.close()
            
            print(f"\n📊 Final Stats:")
            print(f"   Total Processed: {self.processed_count}")
            print(f"   RAG Hits: {self.rag_hits}")
            print(f"   RAG Usage: {(self.rag_hits/self.processed_count*100 if self.processed_count > 0 else 0):.1f}%")

if __name__ == "__main__":
    consumer = EnhancedQwenConsumer()
    consumer.run()
