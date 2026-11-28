# The Docker CLI binary only. The connector talks to the host daemon
# through the mounted socket /var/run/docker.sock.
FROM docker:27.3.1-cli AS dockercli

FROM python:3.12-slim
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
ENV PYTHONUNBUFFERED=1
EXPOSE 8070
# Runs as root so it can use the Docker socket. Demo only.
CMD ["python", "-m", "app.main"]
