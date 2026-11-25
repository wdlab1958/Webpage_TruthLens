"""C5 — single source of the product version, and install-root resolution in both layouts."""
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))


def test_version_file_is_the_single_source():
    from api.server import app
    from core.version import __version__
    file_version = open(os.path.join(REPO, "VERSION"), encoding="utf-8").read().strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+([-+][0-9A-Za-z.]+)?", file_version)
    assert __version__ == file_version == app.version
    from fastapi.testclient import TestClient
    assert TestClient(app).get("/health").json()["version"] == file_version
    # no second hard-coded product version in the server
    src = open(os.path.join(REPO, "services", "ai-core", "src", "api", "server.py"), encoding="utf-8").read()
    assert 'version="2.0.0"' not in src and 'version="1.0.0"' not in src


def test_other_manifests_agree_with_version_file():
    import json
    v = open(os.path.join(REPO, "VERSION"), encoding="utf-8").read().strip()
    for rel in ("services/dashboard/package.json", "services/gateway/package.json", "packages/js-sdk/package.json"):
        assert json.load(open(os.path.join(REPO, rel), encoding="utf-8"))["version"] == v, rel
    changelog = open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8").read()
    assert f"## [{v}] - 2026-11-26" in changelog


def test_repo_root_in_repository_layout(monkeypatch):
    from core import paths
    monkeypatch.delenv("TRUTHLENS_HOME", raising=False)
    assert str(paths.repo_root()) == REPO
    monkeypatch.setenv("TRUTHLENS_HOME", "/srv/truthlens")
    assert str(paths.repo_root()) == "/srv/truthlens"


def test_repo_root_in_container_layout(tmp_path):
    """/app/src/core/paths.py must resolve to /app (the old parents[4] raised IndexError there)."""
    app_dir = tmp_path / "app"
    (app_dir / "src" / "core").mkdir(parents=True)
    shutil.copy(os.path.join(REPO, "services", "ai-core", "src", "core", "paths.py"), app_dir / "src" / "core")
    (app_dir / "src" / "core" / "__init__.py").write_text("")
    (app_dir / "VERSION").write_text("9.9.9\n")
    shutil.copy(os.path.join(REPO, "services", "ai-core", "src", "core", "version.py"), app_dir / "src" / "core")
    env = {k: v for k, v in os.environ.items() if k not in ("TRUTHLENS_HOME", "TRUTHLENS_VERSION_FILE", "PYTHONPATH")}
    out = subprocess.run([sys.executable, "-c",
                          "from core import paths, version; print(paths.repo_root()); print(version.__version__)"],
                         cwd=str(app_dir / "src"), env=env, capture_output=True, text=True, check=True).stdout.split()
    assert out == [str(app_dir), "9.9.9"]
