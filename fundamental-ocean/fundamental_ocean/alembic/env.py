from logging.config import fileConfig
import os
import re
from dotenv import load_dotenv

from sqlalchemy import engine_from_config, create_engine
from sqlalchemy import pool

from alembic import context

# Load environment variables
load_dotenv()

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Determine which schema to use based on ENV environment variable
# This allows the same migrations to target different schemas
# Using shared env_utils to avoid duplication with config.py
try:
    from fundamental_ocean.env_utils import get_schema

    target_schema = get_schema()
except ImportError:
    # Fallback if env_utils not available (e.g., during initial setup)
    env = os.getenv("ENV", "dev").lower()
    target_schema = "public" if env == "prod" else "dev"

# Validate schema name to prevent SQL injection
# PostgreSQL identifiers must start with letter/underscore, contain only alphanumeric/underscore
if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", target_schema):
    raise ValueError(
        f"Invalid schema name: {target_schema}. Must be a valid PostgreSQL identifier."
    )

# Get database URL from environment or config
database_url = os.getenv("DATABASE_URL")
if not database_url:
    # Fallback to config.py connection string
    try:
        from fundamental_ocean.config import get_database_url

        database_url = get_database_url()
    except ImportError:
        pass

if not database_url:
    raise ValueError(
        "No database URL found. Either set DATABASE_URL environment variable "
        "or ensure fundamental_ocean.config is properly configured."
    )

# Don't set in config to avoid ConfigParser interpolation issues with % characters
# Instead, we'll use database_url directly in the migration functions

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = None

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table_schema=target_schema,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = create_engine(
        database_url,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        # Create schema if it doesn't exist (needed for dev/test environments)
        # This must happen before alembic tries to create the version table
        # Note: PostgreSQL doesn't support parameterized schema names in CREATE SCHEMA
        # or SET search_path because schema names must be identifiers, not values.
        # We validate target_schema above using regex to prevent SQL injection.
        from sqlalchemy import text

        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {target_schema}"))
        connection.commit()

        # Set search_path to target schema for the connection
        # This ensures all DDL operations happen in the correct schema
        connection.execute(text(f"SET search_path TO {target_schema}, public"))
        connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            version_table_schema=target_schema,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
