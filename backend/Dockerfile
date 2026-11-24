FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements-dev.txt
COPY . .
EXPOSE 5000
# Development-only image; Compose binds the source tree and exposes the port on 127.0.0.1.
# nosemgrep: dockerfile.security.missing-user.missing-user
CMD ["flask", "--app", "app", "run", "--host=0.0.0.0", "--reload"]
