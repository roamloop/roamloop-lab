FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ENABLE_WEB_INTERFACE=false GRADIO_ANALYTICS_ENABLED=False HF_HUB_DISABLE_TELEMETRY=1 \
    HOST=0.0.0.0 PORT=8000 HOME=/srv/roamloop
RUN useradd --create-home --uid 1000 --home-dir /srv/roamloop user
WORKDIR /app
COPY LICENSE NOTICE NOTICE.simulator README.md pyproject.toml openenv.yaml ./
COPY roamloop_lab_env ./roamloop_lab_env
COPY server ./server
RUN python -m pip install --no-cache-dir .
USER user
EXPOSE 8000
CMD ["server"]
