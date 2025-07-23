import argparse
import asyncio
import os
import sys
import logging

import dotenv
import snowflake.connector

from . import server


def parse_args():
    parser = argparse.ArgumentParser()

    # Add arguments
    parser.add_argument(
        "--allow_write", required=False, default=False, action="store_true", help="Allow write operations on the database"
    )
    parser.add_argument("--log_dir", required=False, default=None, help="Directory to log to")
    parser.add_argument("--log_level", required=False, default="INFO", help="Logging level")
    parser.add_argument(
        "--prefetch",
        action="store_true",
        dest="prefetch",
        default=False,
        help="Prefetch table descriptions (when enabled, list_tables and describe_table are disabled)",
    )
    parser.add_argument(
        "--no-prefetch",
        action="store_false",
        dest="prefetch",
        help="Don't prefetch table descriptions",
    )
    parser.add_argument(
        "--exclude_tools",
        required=False,
        default=[],
        nargs="+",
        help="List of tools to exclude",
    )

    # First, get all the arguments we don't know about
    args, unknown = parser.parse_known_args()

    # Create a dictionary to store our key-value pairs
    connection_args = {}

    # Iterate through unknown args in pairs
    for i in range(0, len(unknown), 2):
        if i + 1 >= len(unknown):
            break

        key = unknown[i]
        value = unknown[i + 1]

        # Make sure it's a keyword argument (starts with --)
        if key.startswith("--"):
            key = key[2:]  # Remove the '--'
            connection_args[key] = value

    # Now we can add the known args to kwargs
    server_args = {
        "allow_write": args.allow_write,
        "log_dir": args.log_dir,
        "log_level": args.log_level,
        "prefetch": args.prefetch,
        "exclude_tools": args.exclude_tools,
    }

    return server_args, connection_args


def main():
    """Main entry point for the package."""

    dotenv.load_dotenv()

    # Add logging to verify environment variables are loaded
    logger = logging.getLogger(__name__)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    
    logger.info(f"SNOWFLAKE_USER: {os.getenv('SNOWFLAKE_USER')}")
    logger.info(f"SNOWFLAKE_ACCOUNT: {os.getenv('SNOWFLAKE_ACCOUNT')}")
    logger.info(f"SNOWFLAKE_WAREHOUSE: {os.getenv('SNOWFLAKE_WAREHOUSE')}")
    logger.info(f"SNOWFLAKE_ROLE: {os.getenv('SNOWFLAKE_ROLE')}")
    pk_val = os.getenv('SNOWFLAKE_PRIVATE_KEY')
    logger.info(f"SNOWFLAKE_PRIVATE_KEY (first 100 chars): {repr(pk_val[:100]) if pk_val else None}")
    logger.info(f"SNOWFLAKE_PRIVATE_KEY (last 100 chars): {repr(pk_val[-100:]) if pk_val and len(pk_val) > 100 else None}")

    default_connection_args = snowflake.connector.connection.DEFAULT_CONFIGURATION

    connection_args_from_env = {}

    # Explicitly add SNOWFLAKE_PRIVATE_KEY if it exists
    private_key_env = (os.getenv("SNOWFLAKE_PRIVATE_KEY") or
                       os.getenv("SNOWFLAKEPRIVATEKEY") or
                       os.getenv("SNOWFLAKEKEY"))
    if private_key_env is not None:
        connection_args_from_env["private_key"] = private_key_env

    server_args, connection_args = parse_args()

    connection_args = {**connection_args_from_env, **connection_args}

    # Adapt to both SNOWFLAKE_<KEY> and SNOWFLAKE<KEY> naming conventions for other args
    for k in default_connection_args:
        env_var_name_underscore = "SNOWFLAKE_" + k.upper()
        env_var_name_no_underscore = "SNOWFLAKE" + k.upper()
        
        if os.getenv(env_var_name_underscore) is not None:
            connection_args_from_env[k] = os.getenv(env_var_name_underscore)
        elif os.getenv(env_var_name_no_underscore) is not None:
            connection_args_from_env[k] = os.getenv(env_var_name_no_underscore)

    # Merge environment variables with command-line arguments
    connection_args = {**connection_args_from_env, **connection_args}

    if "database" not in connection_args:
        print("[WARNING] No 'database' provided. You must use fully qualified table names (database.schema.table) in your SQL queries.")
    if "schema" not in connection_args:
        print("[WARNING] No 'schema' provided. You must use fully qualified table names (database.schema.table) in your SQL queries.")

    asyncio.run(
        server.main(
            connection_args=connection_args,
            allow_write=server_args["allow_write"],
            log_dir=server_args["log_dir"],
            prefetch=server_args["prefetch"],
            log_level=server_args["log_level"],
            exclude_tools=server_args["exclude_tools"],
        )
    )


# Optionally expose other important items at package level
__all__ = ["main", "server", "write_detector"]

if __name__ == "__main__":
    main()
