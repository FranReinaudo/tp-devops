FROM python:3.12-slim AS dependencies

WORKDIR /imagen

COPY requirements.txt ./

RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim

WORKDIR /imagen
ENV PATH="/opt/venv/bin:${PATH}"

COPY --from=dependencies /opt/venv /opt/venv
COPY app.py db_config.py main.py ./

RUN groupadd --gid 10001 app && \
    useradd --uid 10001 --gid app --create-home \
      --shell /usr/sbin/nologin app

# Quitamos el usuario Root
USER app 

ENTRYPOINT ["python"]

CMD ["main.py"]
