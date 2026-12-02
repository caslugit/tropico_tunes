import os
import tempfile
import unittest
from pathlib import Path

from desktop_launcher import build_application, create_server, prepare_environment


class DesktopLauncherTest(unittest.TestCase):
    def setUp(self):
        self.original_environment = {
            name: os.environ.get(name)
            for name in (
                "TROPICO_INSTANCE_PATH",
                "DATABASE_URL",
                "SECRET_KEY",
                "SESSION_COOKIE_SECURE",
            )
        }

    def tearDown(self):
        for name, value in self.original_environment.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def test_environment_is_persistent(self):
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory)
            prepare_environment(data_dir)
            first_secret = (data_dir / "secret.key").read_text(encoding="utf-8")
            prepare_environment(data_dir)

            self.assertEqual(
                first_secret,
                (data_dir / "secret.key").read_text(encoding="utf-8"),
            )
            self.assertEqual(os.environ["DATABASE_URL"], "sqlite:///tropico.db")
            self.assertTrue((data_dir / "data").is_dir())

    def test_packaged_application_boots_and_seeds_database(self):
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory)
            app = build_application(data_dir)
            server, port = create_server(app)
            try:
                response = app.test_client().get("/")
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"TR\xc3\x93PICO", response.data)
                self.assertTrue((data_dir / "data" / "tropico.db").exists())
                self.assertGreaterEqual(port, 5057)
            finally:
                server.server_close()
                from app.extensions import db

                with app.app_context():
                    db.session.remove()
                    db.engine.dispose()


if __name__ == "__main__":
    unittest.main()
