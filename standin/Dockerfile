FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY requirements.txt .
COPY requirements.lock /tmp/runtime.lock
RUN pip install --no-cache-dir -c /tmp/runtime.lock -r requirements.txt
COPY app.py .
RUN mkdir -p /data && chown 1000:1000 /data
ENV PYTHONUNBUFFERED=1
USER 1000:1000
EXPOSE 8090
CMD ["python", "app.py"]
