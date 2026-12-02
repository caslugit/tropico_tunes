import re
import sqlite3
from pathlib import Path
from runpy import run_path

from werkzeug.test import Client


def test_android_store_requires_app_cookie_and_preserves_local_data(tmp_path):
    launcher = Path(__file__).resolve().parents[1] / "android/app/src/main/python/tropico_android.py"
    create_store = run_path(str(launcher))["create_store"]
    origin = "http://127.0.0.1:5057"
    client = Client(create_store(str(tmp_path), "android-test-token"))

    assert client.get("/", base_url=origin).status_code == 403
    client.set_cookie("tropico_native", "invalid", domain="127.0.0.1")
    assert client.get("/", base_url=origin).status_code == 403
    client.set_cookie("tropico_native", "android-test-token", domain="127.0.0.1")
    assert client.get("/", base_url=origin).status_code == 200
    assert client.get("/static/css/main.css", base_url=origin).status_code == 200

    login = client.get("/login", base_url=origin)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', login.text).group(1)
    response = client.post(
        "/login", base_url=origin,
        data={"email": "admin@tropico.com.br", "password": "Admin@123", "csrf_token": csrf},
        headers={"Referer": origin + "/login"},
    )
    assert response.status_code == 302
    assert client.get("/admin", base_url=origin).status_code == 200

    with sqlite3.connect(tmp_path / "tropico.db") as database:
        database.execute("UPDATE products SET name = ? WHERE slug = ?",
                         ("Nome editado no celular", "camiseta-sol-nascente"))

    restarted = Client(create_store(str(tmp_path), "new-token"))
    restarted.set_cookie("tropico_native", "new-token", domain="127.0.0.1")
    assert "Nome editado no celular" in restarted.get("/", base_url=origin).text
