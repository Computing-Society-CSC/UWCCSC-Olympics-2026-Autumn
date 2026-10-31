# config.py - 集中读取 .env / 环境变量的配置模块
#
# 所有密钥、数据库连接、端口、赛事时间等可变配置都放在项目根目录的 .env 文件中，
# 本模块负责读取并提供给 backend/core.py、run.py、Testconnection.py 等使用。
import ipaddress
import os
from datetime import datetime
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE = os.path.join(BASE_DIR, '.env')

# override=True：.env 中的值始终生效，避免被系统中同名的无关环境变量（例如
# 某些工具设置的全局 DEBUG=release）覆盖，保证“改 .env 重启即生效”。
# 容器/CI 中若不想让 .env 生效，请不要把 .env 放进镜像（见 .dockerignore）。
load_dotenv(ENV_FILE, override=True)


def get_env(name, default=None):
    """读取环境变量；空字符串按未设置处理，返回默认值。"""
    value = os.getenv(name)
    if value is None:
        return default
    value = value.strip()
    return value if value else default


def get_bool(name, default=False):
    """读取布尔型环境变量，接受 1/true/yes/on。"""
    value = get_env(name)
    if value is None:
        return default
    return value.lower() in ('1', 'true', 'yes', 'on')


# ============= Flask 服务配置 =============
SECRET_KEY = get_env('SECRET_KEY', 'please enter key')

# 监听地址与端口（局域网访问需 0.0.0.0；80 端口在 Windows 上通常需要管理员权限）
HOST = get_env('HOST', '0.0.0.0')
PORT = int(get_env('PORT', '80'))

# 调试模式：默认关闭，避免 Werkzeug 调试器和自动重载对外暴露；仅本机开发时显式设为 true
DEBUG = get_bool('DEBUG', False)


# ============= MySQL 配置 =============
# 方式一：直接提供完整连接串（设置后优先级最高，下面的 SQL_* 会被忽略）
DATABASE_URL = get_env('DATABASE_URL')

if not DATABASE_URL:
    # 方式二：分开配置各字段，便于单独维护账号密码
    SQL_USER = get_env('SQL_USER', 'root')
    SQL_PASSWORD = get_env('SQL_PASSWORD', '')
    SQL_HOST = get_env('SQL_HOST', 'localhost')
    SQL_PORT = get_env('SQL_PORT', '3306')
    SQL_DATABASE = get_env('SQL_DATABASE', 'olympics2026')
    SQL_CHARSET = get_env('SQL_CHARSET', 'utf8mb4')

    DATABASE_URL = (
        f"mysql+pymysql://{quote_plus(SQL_USER)}:{quote_plus(SQL_PASSWORD)}"
        f"@{SQL_HOST}:{SQL_PORT}/{SQL_DATABASE}?charset={SQL_CHARSET}"
    )
    # 供日志/自检使用的脱敏连接串（密码替换为 ***）
    DATABASE_URL_MASKED = (
        f"mysql+pymysql://{SQL_USER}:***@{SQL_HOST}:{SQL_PORT}/{SQL_DATABASE}"
        f"?charset={SQL_CHARSET}"
    )
else:
    SQL_USER = SQL_HOST = SQL_DATABASE = None


def mask_database_url(url):
    """隐藏连接串中的密码，避免日志泄露。"""
    if not url or '@' not in url:
        return url
    scheme, rest = url.split('://', 1) if '://' in url else ('', url)
    credentials, host_part = rest.rsplit('@', 1)
    user = credentials.split(':', 1)[0]
    prefix = f"{scheme}://" if scheme else ''
    return f"{prefix}{user}:***@{host_part}"


DATABASE_URL_SAFE = DATABASE_URL_MASKED if not get_env('DATABASE_URL') else mask_database_url(DATABASE_URL)


# ============= 赛事时间配置 =============
# 六天赛程的日期，用于判断赛事属于哪一天
EVENT_DATES = {
    'day1': get_env('EVENT_DAY1', '2026-11-09'),
    'day2': get_env('EVENT_DAY2', '2026-11-10'),
    'day3': get_env('EVENT_DAY3', '2026-11-11'),
    'day4': get_env('EVENT_DAY4', '2026-11-12'),
    'day5': get_env('EVENT_DAY5', '2026-11-13'),
    'day6': get_env('EVENT_DAY6', '2026-11-14'),
}

# Final-day results unlock time (the management setting can override this default).
THIRD_DAY_RELEASE_TIME = get_env('THIRD_DAY_RELEASE_TIME', '2026-11-14 20:00:00')

try:
    RELEASE_TIME = datetime.strptime(THIRD_DAY_RELEASE_TIME, '%Y-%m-%d %H:%M:%S')
except ValueError:
    raise ValueError(
        f"THIRD_DAY_RELEASE_TIME 格式错误: {THIRD_DAY_RELEASE_TIME!r}，"
        "应为 'YYYY-MM-DD HH:MM:SS'"
    )


def _is_loopback_host(host):
    """判断监听地址是否仅限本机回环（含整个 127.0.0.0/8 与 IPv6 ::1）。"""
    if not host:
        return False
    if host == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host.strip('[]')).is_loopback
    except ValueError:
        return False


def warn_if_unconfigured():
    """缺少关键配置时给出明确提示，便于排查连接问题。"""
    if not get_env('DATABASE_URL') and not get_env('SQL_PASSWORD'):
        print(
            "[config] 警告：未配置 SQL_PASSWORD（或 DATABASE_URL），"
            f"当前使用的连接串为 {DATABASE_URL_SAFE}"
        )
    if SECRET_KEY == 'please enter key':
        print("[config] 警告：SECRET_KEY 仍为默认值，请在 .env 中修改后再对外部署")
    if DEBUG and not _is_loopback_host(HOST):
        print(
            "[config] 严重警告：DEBUG=true 且 HOST 为对外地址"
            f"（当前 HOST={HOST}），Werkzeug 交互式调试器将暴露到网络，"
            "存在远程代码执行风险！正式部署请设置 DEBUG=false，"
            "或仅在 HOST=127.0.0.1 时开启调试。"
        )
