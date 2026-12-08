"""Проверка согласованности файлов Docker (без запуска Docker)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_dockerfile_basics():
    text = read("Dockerfile")
    assert text.startswith("FROM python:3.")
    for needle in ("WORKDIR /app", "requirements-dev.txt", "USER app",
                   'CMD ["python", "run.py"]', "VOLUME /data"):
        assert needle in text


def test_dockerfile_copies_requirements_before_sources():
    text = read("Dockerfile")
    assert text.index("COPY requirements.txt") < text.index("pip install")
    assert text.index("pip install") < text.index("COPY --chown=app:app . .")


def test_db_and_logs_live_on_the_volume():
    text = read("Dockerfile")
    assert "PRF_DB_PATH=/data/prf.db" in text
    assert "PRF_LOG_DIR=/data/logs" in text
    compose = read("docker-compose.yml")
    assert compose.count("./data:/data") == 3
    assert "PRF_DB_PATH: /data/prf.db" in compose


def test_compose_has_expected_services():
    compose = read("docker-compose.yml")
    for service in ("tests", "cli", "web", "app"):
        assert re.search(rf"^  {service}:", compose, re.M), service
    assert '"pytest", "-q"' in compose
    assert "prf.cli" in compose
    assert "QT_QPA_PLATFORM: xcb" in compose


def test_dockerfile_gives_app_user_write_access():
    text = read("Dockerfile")
    assert "chown app:app /app /data" in text


def test_wslg_override_targets_app_service():
    text = read("docker-compose.wslg.yml")
    assert re.search(r"^  app:", text, re.M)
    assert "/tmp/.X11-unix" in text and "/mnt/wslg" in text


def test_dockerignore_excludes_local_state_but_not_sources():
    lines = read(".dockerignore").split()
    for excluded in (".venv", ".git", "data", "logs", "*.db"):
        assert excluded in lines
    for needed in ("tests", "src", "requirements.txt", "run.py"):
        assert needed not in lines


def test_every_file_the_dockerfile_needs_exists():
    for name in ("requirements.txt", "requirements-dev.txt", "run.py"):
        assert (ROOT / name).is_file()
    assert (ROOT / "src" / "prf" / "cli.py").is_file()
