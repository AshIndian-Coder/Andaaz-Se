# Andaaz Se pipeline — Lambda container image.
#
# python:3.12-slim (not the AWS base image) because Debian ships a full ffmpeg
# in its main repo; the AWS base images don't. awslambdaric supplies the Lambda
# runtime interface, so any base image works.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /var/task

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Lambda container contract: the runtime interface client is the entrypoint,
# the handler is the CMD.
ENTRYPOINT ["python", "-m", "awslambdaric"]
CMD ["app.main.handler"]
