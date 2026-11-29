import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_python_m_app_seed_is_still_a_stub():
    result = subprocess.run(
        [sys.executable, "-m", "app.seed"], cwd=ROOT, capture_output=True, text=True
    )

    assert result.returncode == 1
    assert "seed job not implemented yet" in result.stderr


def test_packaging_includes_the_seed_package_and_tzdata():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert "app.seed" in pyproject["tool"]["setuptools"]["packages"]
    assert "tzdata==2026.5" in pyproject["project"]["dependencies"]
