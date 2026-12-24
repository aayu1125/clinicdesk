import os
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent

# A long fake key, so the key-strength check passes. It protects nothing.
FAKE_KEY = "ci-fake-secret-key-not-used-anywhere-0123456789-abcdefghij"


def test_deploy_check_has_no_warnings(tmp_path):
    empty_env_file = tmp_path / "empty.env"
    empty_env_file.write_text("")
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "DJANGO_ENV_FILE": str(empty_env_file),
        "SECRET_KEY": FAKE_KEY,
        "ALLOWED_HOSTS": "example.com",
        "DATABASE_URL": "postgres://user:pass@127.0.0.1:5432/db",
    }
    result = subprocess.run(  # noqa: S603 - fixed command, no user input
        [
            sys.executable,
            "manage.py",
            "check",
            "--deploy",
            "--fail-level",
            "WARNING",
            "--settings=config.settings.prod",
        ],
        cwd=PROJECT_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
