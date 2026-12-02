"""Start the packaged Flask store inside the Android app process."""

import secrets
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from threading import Thread

from werkzeug.serving import make_server
from werkzeug.wrappers import Response

from app import create_app
from app.extensions import db
from app.models import User
from config import Config


def create_store(data_directory: str, token: str):
    data_path = Path(data_directory)
    data_path.mkdir(parents=True, exist_ok=True)
    secret_file = data_path / "session.key"
    if not secret_file.exists():
        pending_key = secret_file.with_suffix(".tmp")
        pending_key.write_text(secrets.token_urlsafe(48), encoding="ascii")
        pending_key.replace(secret_file)

    class AndroidConfig(Config):
        SECRET_KEY = secret_file.read_text(encoding="ascii")
        SQLALCHEMY_DATABASE_URI = "sqlite:///tropico.db"
        SESSION_COOKIE_SECURE = False  # WebView connects over HTTP on loopback.
        TRUSTED_HOSTS = ["127.0.0.1"]
        ADDRESS_GEOLOCATION_ENABLED = False

    app = create_app(AndroidConfig, instance_path=data_path)
    with app.app_context():
        db.create_all()
        needs_demo_data = User.query.first() is None
    if needs_demo_data:
        result = app.test_cli_runner().invoke(args=["seed"])
        if result.exit_code != 0:
            raise RuntimeError("Falha ao preparar o banco local.") from result.exception

    token_bytes = token.encode("ascii")

    def webview_only(environ, start_response):
        # Other apps can connect to loopback, but cannot read our WebView cookie.
        try:
            cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("tropico_native")
        except CookieError:
            cookie = None
        if cookie is None or not secrets.compare_digest(
            cookie.value.encode("utf-8"), token_bytes
        ):
            return Response(status=403)(environ, start_response)
        return app(environ, start_response)

    return webview_only


def start(data_directory: str, token: str) -> int:
    server = make_server("127.0.0.1", 0, create_store(data_directory, token), threaded=True)
    Thread(target=server.serve_forever, name="tropico-android-server", daemon=True).start()
    return server.server_port
