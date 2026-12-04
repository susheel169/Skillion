FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 skillion \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin skillion
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
COPY question_bank ./question_bank
COPY recruitment_bank ./recruitment_bank
COPY intelligence_bank ./intelligence_bank
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log", "--no-server-header"]
