FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PYTHONPATH=/app/src \
    PRF_DB_PATH=/data/prf.db \
    PRF_LOG_DIR=/data/logs \
    QT_QPA_PLATFORM=offscreen

# Системные библиотеки для Qt (offscreen для тестов, xcb для окна через X-сервер)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libglib2.0-0 libdbus-1-3 libfontconfig1 fonts-dejavu-core \
        libxkbcommon0 libxkbcommon-x11-0 libx11-xcb1 libxcb-cursor0 libxcb-icccm4 \
        libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
        libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /data \
    && chown app:app /app /data
COPY --chown=app:app . .

USER app
VOLUME /data

CMD ["python", "run.py"]

EXPOSE 8000
