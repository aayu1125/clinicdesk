import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
FAKE_KEY = "k" * 50

CODE = (
    "import importlib, json, sys; "
    "m = importlib.import_module(sys.argv[1]); "
    "print(json.dumps({'DEBUG': m.DEBUG, 'ALLOWED_HOSTS': m.ALLOWED_HOSTS}))"
)


def load_settings(module, tmp_path, env_vars=None):
    """Import a settings module in a fresh Python process with a controlled environment."""
    empty_env_file = tmp_path / "empty.env"
    empty_env_file.write_text("")
    env = {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
        "DJANGO_ENV_FILE": str(empty_env_file),
        "DATABASE_URL": "postgres://user:pass@127.0.0.1:5433/db",
        **(env_vars or {}),
    }
    return subprocess.run(  # noqa: S603 - fixed command, no user input
        [sys.executable, "-c", CODE, module],
        cwd=PROJECT_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_prod_refuses_to_load_without_secret_key(tmp_path):
    result = load_settings("config.settings.prod", tmp_path)
    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr


def test_prod_forces_debug_off_even_if_environment_says_true(tmp_path):
    result = load_settings(
        "config.settings.prod", tmp_path, {"SECRET_KEY": FAKE_KEY, "DEBUG": "True"}
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["DEBUG"] is False


def test_allowed_hosts_becomes_a_list_of_hosts(tmp_path):
    result = load_settings(
        "config.settings.prod",
        tmp_path,
        {"SECRET_KEY": FAKE_KEY, "ALLOWED_HOSTS": "a.example,b.example"},
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["ALLOWED_HOSTS"] == ["a.example", "b.example"]
