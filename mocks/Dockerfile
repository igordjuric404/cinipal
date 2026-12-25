FROM python:3.12-slim

RUN groupadd --gid 1000 cinipal \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin cinipal

WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.32.1

COPY mocks ./mocks
RUN chown -R 1000:1000 /app

USER 1000:1000
CMD ["python", "-m", "mocks.server"]
