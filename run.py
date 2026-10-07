# run.py - CSC Olympics 2026 backend entrypoint
import socket
import sys
from urllib.parse import quote

import config

import core
import routes_public  # noqa: F401
import routes_management  # noqa: F401
import routes_sports  # noqa: F401


def main():
    # 兼容 GBK 控制台：emoji 等无法编码的字符降级为 '?'，避免启动即崩溃
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors='replace')
        except (AttributeError, ValueError):
            pass

    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
    except Exception:
        local_ip = "无法获取IP"

    # 80 是默认 HTTP 端口，浏览器地址栏可省略 :80
    suffix = '' if config.PORT == 80 else f':{config.PORT}'
    key_path = quote(config.SECRET_KEY, safe='')

    config.warn_if_unconfigured()

    print("\n" + "=" * 60)
    print("🚀 CSC Olympics 2026 Server is running!")
    print("=" * 60)
    print(f"📱 本地访问: http://127.0.0.1{suffix}")
    print(f"🌐 局域网访问: http://{local_ip}{suffix}")
    print(f"🔑 管理后台: http://127.0.0.1{suffix}/{key_path}/management/")
    print(f"⚙️  监听: {config.HOST}:{config.PORT}"
          f"（.env 中的 HOST / PORT，DEBUG={config.DEBUG}）")
    print(f"🗄️  数据库: {config.DATABASE_URL_SAFE}")
    print("=" * 60 + "\n")

    # extra_files：让重载器同时监听 .env，改完 .env 保存即自动重启生效
    # （仅在 DEBUG=True 时生效；DEBUG=False 需手动重启）
    core.app.run(host=config.HOST, port=config.PORT,
                 debug=config.DEBUG, threaded=True,
                 extra_files=[config.ENV_FILE])


if __name__ == '__main__':
    main()
