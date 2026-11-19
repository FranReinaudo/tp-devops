# Etapa 1: instalacion de dependencias en un entorno virtual aislado
FROM python:3.12-slim AS dependencies

WORKDIR /imagen

COPY requirements.txt ./

# El venv se crea sin pip: la etapa final recibe solo las dependencias de la API.
# Formato exec para que Semgrep pueda analizar las instrucciones (ver docs/PARTE_2.md).
RUN ["python", "-m", "venv", "--without-pip", "/opt/venv"]
RUN ["python", "-m", "pip", "--python", "/opt/venv", "install", "--no-cache-dir", "-r", "requirements.txt"]

# Etapa 2: ejecucion (Multistaging)
FROM python:3.12-slim

WORKDIR /imagen
ENV PATH="/opt/venv/bin:${PATH}"

COPY --from=dependencies /opt/venv /opt/venv
# Solo los modulos de la API; nada de README, env.example ni Dockerfile.
COPY app.py db_config.py main.py ./

RUN ["groupadd", "--gid", "10001", "app"]
RUN ["useradd", "--uid", "10001", "--gid", "app", "--create-home", "--shell", "/usr/sbin/nologin", "app"]

# Quitamos el usuario Root
USER app

ENTRYPOINT ["python"]

CMD ["main.py"]
