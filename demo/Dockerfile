FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

WORKDIR /srv/app
COPY requirements.txt /srv/requirements.txt
COPY requirements.lock /tmp/runtime.lock
RUN pip install --no-cache-dir -c /tmp/runtime.lock -r /srv/requirements.txt
COPY app/ /srv/app/

ENV PYTHONUNBUFFERED=1
USER 1000:1000
EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
