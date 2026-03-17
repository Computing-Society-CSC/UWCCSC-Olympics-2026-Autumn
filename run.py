# run.py - CSC Olympics 2026 backend entrypoint
import core
import routes_public  # noqa: F401
import routes_management  # noqa: F401
import routes_sports  # noqa: F401


def main():
    import socket
    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
    except:
        local_ip = "无法获取IP"

    print("\n" + "="*60)
    print("🚀 CSC Olympics 2026 Server is running!")
    print("="*60)
    print(f"📱 本地访问: http://127.0.0.1:5000")
    print(f"🌐 局域网访问: http://{local_ip}:5000")
    print(f"🔑 管理密钥: {core.app.secret_key}")
    print("="*60 + "\n")

    core.app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)


if __name__ == '__main__':
    main()
