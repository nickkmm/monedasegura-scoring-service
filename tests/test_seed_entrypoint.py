import os
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_python_m_app_seed_without_database_url_exits_2_with_one_line():
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    result = subprocess.run(
        [sys.executable, "-m", "app.seed"], cwd=ROOT, env=env, capture_output=True, text=True
    )

    assert result.returncode == 2
    lines = result.stderr.splitlines()
    assert len(lines) == 1
    assert lines[0].strip()
    assert "DATABASE_URL" in lines[0]
    assert "Traceback" not in result.stderr


def test_packaging_includes_the_seed_package_and_tzdata():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert "app.seed" in pyproject["tool"]["setuptools"]["packages"]
    assert "tzdata==2026.5" in pyproject["project"]["dependencies"]
