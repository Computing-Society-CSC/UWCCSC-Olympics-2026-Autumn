# run.py - CSC Olympics 2026 backend entrypoint
import socket
import sys
from urllib.parse import quote

from backend import app
from backend import config


def main():
    # Replace characters unsupported by GBK consoles with '?' to prevent startup failures.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors='replace')
        except (AttributeError, ValueError):
            pass

    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
    except Exception:
        local_ip = "IP unavailable"

    # Browsers may omit :80 because it is the default HTTP port.
    suffix = '' if config.PORT == 80 else f':{config.PORT}'
    key_path = quote(config.SECRET_KEY, safe='')

    config.warn_if_unconfigured()

    print("\n" + "=" * 60)
    print("🚀 CSC Olympics 2026 Server is running!")
    print("=" * 60)
    print(f"📱 Local: http://127.0.0.1{suffix}")
    print(f"🌐 LAN: http://{local_ip}{suffix}")
    print(f"🔑 Management: http://127.0.0.1{suffix}/{key_path}/management/")
    print(f"⚙️  Listening on: {config.HOST}:{config.PORT}"
          f" (HOST / PORT from .env, DEBUG={config.DEBUG})")
    print(f"🗄️  Database: {config.DATABASE_URL_SAFE}")
    print("=" * 60 + "\n")

    # extra_files makes the reloader watch .env and restart after changes.
    # This applies only with DEBUG=True; restart manually when DEBUG=False.
    app.run(host=config.HOST, port=config.PORT,
            debug=config.DEBUG, threaded=True,
            extra_files=[config.ENV_FILE])


if __name__ == '__main__':
    main()
