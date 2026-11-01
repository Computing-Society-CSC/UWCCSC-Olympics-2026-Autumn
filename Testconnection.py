# Testconnection.py - Database connection diagnostic.
# Read connection settings from .env through config.py; redact passwords in output.
from sqlalchemy import create_engine, text

from backend import config

print(f".env file: {config.ENV_FILE}")
print(f"Database URL: {config.DATABASE_URL_SAFE}")

try:
    engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
    with engine.connect() as connection:
        connection.execute(text('SELECT 1'))
    print("MySQL connection successful.")
except Exception as e:
    print(f"MySQL connection failed: {e}")
