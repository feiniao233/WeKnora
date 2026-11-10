"""Exercise developer commands without reading local credentials or touching a DB.

Run with: python3 scripts/test_dev_commands.py
Requires bash, make, and Python 3. External commands record their argv/env at
the process boundary; only synthetic credentials are used in temporary trees.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote, unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]


class DeveloperCommandsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="weknora-dev-commands-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "scripts").mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.record = self.root / "invocation.json"
        for name in ("migrate.sh", "check-env.sh"):
            shutil.copy2(ROOT / "scripts" / name, self.root / "scripts" / name)
        shutil.copy2(ROOT / "Makefile", self.root / "Makefile")
        (self.root / "VERSION").write_text("0.9.0\n")
        # Use a clean environment so shell helpers cannot connect to real services.
        self.env = {
            "PATH": f"{self.bin}{os.pathsep}{os.defpath}",
            "RECORD_PATH": str(self.record),
            "DB_PASSWORD": "synthetic-db-password",
        }
        (self.bin / "python3").symlink_to(sys.executable)
        self.command("migrate", """import json, os, sys
from pathlib import Path
Path(os.environ['RECORD_PATH']).write_text(json.dumps(sys.argv[1:]))
""")

    def command(self, name, body):
        path = self.bin / name
        path.write_text(f"#!{sys.executable}\n{body}")
        path.chmod(0o755)

    def run_command(self, *args, cwd=None):
        return subprocess.run(
            args, cwd=cwd or self.root, env=self.env,
            text=True, capture_output=True, timeout=15,
        )

    def migrate(self, *args, cwd=None):
        result = self.run_command("bash", str(self.root / "scripts/migrate.sh"), *args, cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result, json.loads(self.record.read_text())

    def test_migration_logs_do_not_expose_credentials(self):
        password = self.env["DB_PASSWORD"]
        self.env["DB_URL"] = f"postgres://dbuser:{password}@localhost/example?sslmode=verify-full"
        result, _ = self.migrate("up")
        output = result.stdout + result.stderr
        self.assertNotIn(password, output)
        self.assertNotIn(self.env["DB_URL"], output)

    def test_migration_preserves_explicit_tls_modes(self):
        for mode in ("require", "prefer", "verify-full", "disable"):
            with self.subTest(mode=mode):
                self.env["DB_URL"] = f"postgres://localhost/example?sslmode={mode}"
                _, argv = self.migrate("version")
                self.assertEqual(argv[argv.index("-database") + 1], self.env["DB_URL"])

    def test_migration_defaults_tls_only_when_unspecified(self):
        for query, suffix in (("", "?sslmode=disable"), ("?connect_timeout=3", "&sslmode=disable")):
            with self.subTest(query=query):
                self.env["DB_URL"] = f"postgres://localhost/example{query}"
                _, argv = self.migrate("version")
                self.assertEqual(argv[argv.index("-database") + 1], self.env["DB_URL"] + suffix)

    def test_migration_password_is_data_not_python_source(self):
        password = "synthetic'\\password @:/?#%\nnext"
        self.env["DB_PASSWORD"] = password
        _, argv = self.migrate("version")
        url = argv[argv.index("-database") + 1]
        self.assertEqual(unquote(urlsplit(url).password), password)
        self.assertIn(quote(password, safe=""), url)

    def test_missing_python_requires_an_explicit_url(self):
        (self.bin / "python3").unlink()
        for name in ("bash", "dirname"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.env["PATH"] = str(self.bin)
        result = self.run_command("bash", "scripts/migrate.sh", "version")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DB_URL", result.stdout + result.stderr)
        self.assertFalse(self.record.exists())
        self.env["DB_URL"] = "postgres://localhost/example?sslmode=require"
        self.migrate("version")

    def test_migration_arguments_keep_spaces(self):
        self.env["MIGRATIONS_DIR"] = str(self.root / "migration files")
        self.env["DB_URL"] = "postgres://localhost/example?application_name=migration check&sslmode=require"
        for args in (("up",), ("down",), ("version",), ("goto", "12"), ("force", "-1")):
            with self.subTest(args=args):
                _, argv = self.migrate(*args)
                expected = ["-path", self.env["MIGRATIONS_DIR"], "-database", self.env["DB_URL"], args[0]]
                expected += ["--", "-1"] if args[0] == "force" else list(args[1:])
                self.assertEqual(argv, expected)

    def test_migration_default_directory_is_independent_of_cwd(self):
        outside = self.root / "outside"
        outside.mkdir()
        _, argv = self.migrate("version", cwd=outside)
        migration_path = Path(argv[argv.index("-path") + 1])
        self.assertEqual((outside / migration_path).resolve(), self.root / "migrations/versioned")

    def test_environment_check_reports_presence_without_secrets(self):
        values = {
            "DB_DRIVER": "postgres", "DB_HOST": "localhost", "DB_PORT": "5432",
            "DB_USER": "testuser", "DB_PASSWORD": "synthetic-db-secret", "DB_NAME": "example",
            "STORAGE_TYPE": "tos", "TOS_ENDPOINT": "https://example.invalid", "TOS_REGION": "test",
            "TOS_ACCESS_KEY": "synthetic-tos-access", "TOS_SECRET_KEY": "synthetic-tos-secret",
            "TOS_BUCKET_NAME": "test-bucket", "REDIS_ADDR": "localhost:6379",
            "OLLAMA_BASE_URL": "http://localhost:11434",
        }
        (self.root / ".env").write_text("\n".join(f"{k}={v}" for k, v in values.items()))
        for name in ("go", "air", "npm", "docker"):
            self.command(name, "print('test command')\n")
        result = self.run_command("bash", "scripts/check-env.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = result.stdout + result.stderr
        for key in ("DB_PASSWORD", "TOS_ACCESS_KEY", "TOS_SECRET_KEY"):
            self.assertIn(key, output)
            self.assertNotIn(values[key], output)

    def test_production_build_passes_cgo_environment(self):
        self.command("go", """import json, os, sys
from pathlib import Path
if sys.argv[1] == 'env':
    print(os.environ.get(sys.argv[2], '-O2 -g'))
    sys.exit(0)
Path(os.environ['RECORD_PATH']).write_text(json.dumps({
    'args': sys.argv[1:],
    'env': {key: os.environ.get(key) for key in ('CGO_ENABLED', 'CGO_CFLAGS', 'CGO_LDFLAGS')},
}))
""")
        self.command("git", "print('v0.9.0')\n")
        for platform, cflags, ldflags, suffix in (
            ("Linux", "-O2 -g", "-O2 -g", ""),
            ("Darwin", "-O2 -g", "-O2 -g", " -Wl,-no_warn_duplicate_libraries"),
            ("Linux", "-O3", "-L/custom/lib", ""),
        ):
            with self.subTest(platform=platform, cflags=cflags):
                # Preserve Go's optimization defaults and explicit caller flags.
                if cflags == "-O3":
                    self.env.update(CGO_CFLAGS=cflags, CGO_LDFLAGS=ldflags)
                self.command("uname", f"print({platform!r})\n")
                result = self.run_command("make", "--no-print-directory", "build-prod", "GO_BUILD_TAGS=anydoc")
                self.assertEqual(result.returncode, 0, result.stderr)
                invocation = json.loads(self.record.read_text())
                self.assertEqual(invocation["env"], {
                    "CGO_ENABLED": "1", "CGO_CFLAGS": cflags + " -Wno-deprecated-declarations",
                    "CGO_LDFLAGS": ldflags + suffix,
                })
                self.assertEqual(invocation["args"][:3], ["build", "-tags", "anydoc"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
