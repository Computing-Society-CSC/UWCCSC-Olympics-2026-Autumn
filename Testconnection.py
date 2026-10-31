# Testconnection.py - 数据库连接自检脚本
# 连接参数统一来自 .env（通过 config.py 读取），密码在输出中已脱敏。
from sqlalchemy import create_engine, text

from backend import config

print(f".env 文件: {config.ENV_FILE}")
print(f"Database URL: {config.DATABASE_URL_SAFE}")

try:
    engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
    with engine.connect() as connection:
        connection.execute(text('SELECT 1'))
    print("MySQL connection successful.")
except Exception as e:
    print(f"MySQL connection failed: {e}")
