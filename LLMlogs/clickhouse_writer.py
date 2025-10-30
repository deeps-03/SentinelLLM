
import os
import json
import time
import clickhouse_connect
from kafka import KafkaConsumer
from kafka.errors import NoBrokersAvailable
from dotenv import load_dotenv
import logging
import pickle

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

class ClickHouseWriter:
    """Service to write classified logs from Kafka to ClickHouse."""
    
    def __init__(self):
        self.config = {
            'kafka_broker': os.getenv('KAFKA_BROKER', 'kafka:9093'),
            'classified_logs_topic': os.getenv('CLASSIFIED_LOGS_TOPIC', 'classified-logs'),
            'clickhouse_host': os.getenv('CLICKHOUSE_HOST', 'clickhouse-server'),
            'clickhouse_port': int(os.getenv('CLICKHOUSE_PORT', '8123')),
            'clickhouse_user': os.getenv('CLICKHOUSE_USER', 'default'),
            'clickhouse_password': os.getenv('CLICKHOUSE_PASSWORD', ''),
            'clickhouse_database': os.getenv('CLICKHOUSE_DATABASE', 'default'),
            'max_retries': int(os.getenv('MAX_RETRIES', '5')),
            'retry_delay': int(os.getenv('RETRY_DELAY_SECONDS', '5')),
            'checkpoint_file': '/app/checkpoints/clickhouse_checkpoint.pkl'
        }
        
        self.kafka_consumer = None
        self.clickhouse_client = None
        self.checkpoint = {}
        
        self._initialize_kafka_consumer()
        self._initialize_clickhouse_client()
        self._create_clickhouse_table()
        self._load_checkpoint()

    def _initialize_kafka_consumer(self):
        """Initialize Kafka consumer with retries."""
        for attempt in range(self.config['max_retries']):
            try:
                self.kafka_consumer = KafkaConsumer(
                    self.config['classified_logs_topic'],
                    bootstrap_servers=[self.config['kafka_broker']],
                    auto_offset_reset='earliest',
                    enable_auto_commit=False,
                    group_id='clickhouse-writer-group',
                    value_deserializer=lambda x: json.loads(x.decode('utf-8'))
                )
                logger.info(f"Successfully connected to Kafka at {self.config['kafka_broker']}")
                return
            except NoBrokersAvailable:
                logger.warning(f"Kafka brokers not available. Retrying in {self.config['retry_delay']} seconds... (Attempt {attempt + 1}/{self.config['max_retries']})")
                if attempt < self.config['max_retries'] - 1:
                    time.sleep(self.config['retry_delay'])
                else:
                    raise

    def _initialize_clickhouse_client(self):
        """Initialize ClickHouse client with retries."""
        for attempt in range(self.config['max_retries']):
            try:
                self.clickhouse_client = clickhouse_connect.get_client(
                    host=self.config['clickhouse_host'],
                    port=self.config['clickhouse_port'],
                    user=self.config['clickhouse_user'],
                    password=self.config['clickhouse_password'],
                    database=self.config['clickhouse_database']
                )
                self.clickhouse_client.ping()
                logger.info(f"Successfully connected to ClickHouse at {self.config['clickhouse_host']}:{self.config['clickhouse_port']}")
                return
            except Exception as e:
                logger.warning(f"ClickHouse not available. Retrying in {self.config['retry_delay']} seconds... (Attempt {attempt + 1}/{self.config['max_retries']})")
                if attempt < self.config['max_retries'] - 1:
                    time.sleep(self.config['retry_delay'])
                else:
                    raise

    def _create_clickhouse_table(self):
        """Create the logs table in ClickHouse if it doesn't exist."""
        create_table_query = """
        CREATE TABLE IF NOT EXISTS logs (
            timestamp DateTime,
            level String,
            message String,
            service String,
            classification String,
            suggestions String
        ) ENGINE = MergeTree()
        ORDER BY timestamp
        """
        try:
            self.clickhouse_client.command(create_table_query)
            logger.info("ClickHouse table 'logs' is ready.")
        except Exception as e:
            logger.error(f"Failed to create ClickHouse table: {e}")
            raise

    def _load_checkpoint(self):
        """Load checkpoint data from file."""
        try:
            if os.path.exists(self.config['checkpoint_file']):
                with open(self.config['checkpoint_file'], 'rb') as f:
                    self.checkpoint = pickle.load(f)
                logger.info("Loaded checkpoint data")
            else:
                self.checkpoint = {'offset': 0}
                self._save_checkpoint()
                logger.info("Initialized new checkpoint")
        except Exception as e:
            logger.error(f"Error loading checkpoint: {e}")
            self.checkpoint = {'offset': 0}

    def _save_checkpoint(self):
        """Save checkpoint data to file."""
        try:
            os.makedirs(os.path.dirname(self.config['checkpoint_file']), exist_ok=True)
            with open(self.config['checkpoint_file'], 'wb') as f:
                pickle.dump(self.checkpoint, f)
            logger.debug("Checkpoint saved successfully")
        except Exception as e:
            logger.error(f"Error saving checkpoint: {e}")

    def run(self):
        """Main loop to consume from Kafka and write to ClickHouse."""
        logger.info("Starting ClickHouse writer...")
        try:
            self.kafka_consumer.seek_to_beginning()
            if self.checkpoint['offset'] > 0:
                self.kafka_consumer.seek(self.kafka_consumer.partitions_for_topic(self.config['classified_logs_topic'])[0], self.checkpoint['offset'])

            for message in self.kafka_consumer:
                log_data = message.value
                
                # Prepare data for ClickHouse
                data_to_insert = {
                    'timestamp': int(log_data.get('timestamp', time.time())),
                    'level': log_data.get('level'),
                    'message': log_data.get('message'),
                    'service': log_data.get('service'),
                    'classification': log_data.get('classification'),
                    'suggestions': log_data.get('suggestions')
                }
                
                # Insert data into ClickHouse
                try:
                    self.clickhouse_client.insert('logs', [data_to_insert.values()], column_names=list(data_to_insert.keys()))
                    logger.info(f"Inserted log into ClickHouse: {log_data.get('message', '')[:100]}...")
                    self.checkpoint['offset'] = message.offset + 1
                    self._save_checkpoint()
                except Exception as e:
                    logger.error(f"Failed to insert log into ClickHouse: {e}")
        
        except KeyboardInterrupt:
            logger.info("ClickHouse writer stopped by user.")
        except Exception as e:
            logger.error(f"Unexpected error in ClickHouse writer: {e}")
        finally:
            self._cleanup()

    def _cleanup(self):
        """Clean up resources."""
        logger.info("Cleaning up ClickHouse writer...")
        if self.kafka_consumer:
            self.kafka_consumer.close()
            logger.info("Kafka consumer closed.")
        if self.clickhouse_client:
            self.clickhouse_client.close()
            logger.info("ClickHouse client closed.")

def main():
    """Main entry point."""
    try:
        writer = ClickHouseWriter()
        writer.run()
    except Exception as e:
        logger.error(f"Failed to start ClickHouse writer: {e}")
        exit(1)

if __name__ == "__main__":
    main()
