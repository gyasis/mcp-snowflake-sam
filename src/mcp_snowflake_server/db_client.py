import asyncio
import logging
import time
import uuid
from typing import Any
import os
import traceback
import sys

from snowflake.snowpark import Session
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.backends import default_backend
import base64

# Ensure logger is configured to output to stderr for visibility with MCP clients
logger = logging.getLogger(__name__)
if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

class SnowflakeDB:
    AUTH_EXPIRATION_TIME = 1800

    def __init__(self, connection_config: dict):
        # Handle private_key as a file path or string
        private_key_str = connection_config.get("private_key")
        logger.info(f"Raw private_key value (first 100 chars): {repr(private_key_str[:100]) if private_key_str else None}")
        logger.info(f"Raw private_key value (last 100 chars): {repr(private_key_str[-100:]) if private_key_str and len(private_key_str) > 100 else None}")
        if private_key_str and os.path.isfile(private_key_str):
            logger.info(f"private_key is a file path: {private_key_str}")
            try:
                with open(private_key_str, "r") as f:
                    private_key_str = f.read()
                logger.info(f"Read private_key file, length: {len(private_key_str)}")
                connection_config["private_key"] = private_key_str
            except Exception as e:
                logger.error(f"Failed to read private_key file: {e}\n{traceback.format_exc()}")
        # Detect key type
        if private_key_str and "BEGIN" in private_key_str:
            logger.info("Detected PEM format private key.")
            try:
                p_key = serialization.load_pem_private_key(
                    private_key_str.encode(),
                    password=None,  # Set password if your key is encrypted
                    backend=default_backend()
                )
                pkb = p_key.private_bytes(
                    encoding=serialization.Encoding.DER,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption()
                )
                logger.info(f"PEM to DER conversion succeeded. DER length: {len(pkb)}")
                connection_config["private_key"] = pkb
            except Exception as e:
                logger.error(f"PEM to DER conversion failed: {e}\n{traceback.format_exc()}")
        elif private_key_str:
            # Try base64 decode
            logger.info("Attempting base64 decode of private_key.")
            try:
                pkb = base64.b64decode(private_key_str)
                logger.info(f"Base64 decode succeeded. DER length: {len(pkb)}")
                connection_config["private_key"] = pkb
            except Exception as e:
                logger.error(f"Base64 decode failed: {e}\n{traceback.format_exc()}")
        # Log what is being passed to connector
        pk_val = connection_config.get("private_key")
        logger.info(f"Final private_key type: {type(pk_val)}, length: {len(pk_val) if hasattr(pk_val, '__len__') else 'N/A'}")
        self.connection_config = connection_config
        self.session = None
        self.insights: list[str] = []
        self.auth_time = 0
        self.init_task = None  # To store the task reference

    async def _init_database(self):
        """Initialize connection to the Snowflake database"""
        try:
            # Create session without setting specific database and schema
            self.session = Session.builder.configs(self.connection_config).create()

            # Set initial warehouse if provided, but don't set database or schema
            if "warehouse" in self.connection_config:
                self.session.sql(f"USE WAREHOUSE {self.connection_config['warehouse'].upper()}")

            self.auth_time = time.time()
        except Exception as e:
            raise ValueError(f"Failed to connect to Snowflake database: {e}")

    def start_init_connection(self):
        """Start database initialization in the background"""
        # Create a task that runs in the background
        loop = asyncio.get_event_loop()
        self.init_task = loop.create_task(self._init_database())
        return self.init_task

    async def execute_query(self, query: str) -> tuple[list[dict[str, Any]], str]:
        """Execute a SQL query and return results as a list of dictionaries"""
        # If init_task exists and isn't done, wait for it to complete
        if self.init_task and not self.init_task.done():
            await self.init_task
        # If session doesn't exist or has expired, initialize it and wait
        elif not self.session or time.time() - self.auth_time > self.AUTH_EXPIRATION_TIME:
            await self._init_database()

        logger.debug(f"Executing query: {query}")
        try:
            result = self.session.sql(query).to_pandas()
            result_rows = result.to_dict(orient="records")
            data_id = str(uuid.uuid4())

            return result_rows, data_id

        except Exception as e:
            logger.error(f'Database error executing "{query}": {e}')
            raise

    def add_insight(self, insight: str) -> None:
        """Add a new insight to the collection"""
        self.insights.append(insight)

    def get_memo(self) -> str:
        """Generate a formatted memo from collected insights"""
        if not self.insights:
            return "No data insights have been discovered yet."

        memo = "📊 Data Intelligence Memo 📊\n\n"
        memo += "Key Insights Discovered:\n\n"
        memo += "\n".join(f"- {insight}" for insight in self.insights)

        if len(self.insights) > 1:
            memo += f"\n\nSummary:\nAnalysis has revealed {len(self.insights)} key data insights that suggest opportunities for strategic optimization and growth."

        return memo
