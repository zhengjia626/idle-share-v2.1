import os

from app import create_app

if __name__ == "__main__":
    host = os.environ.get("IDLE_SHARE_HOST", "127.0.0.1")
    port = int(os.environ.get("IDLE_SHARE_PORT", "5001"))
    app = create_app()
    app.run(host=host, port=port)
