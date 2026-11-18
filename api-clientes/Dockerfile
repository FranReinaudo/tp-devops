FROM python:3.12-slim

WORKDIR /imagen

COPY requirements.txt . 

RUN ["pip", "install", "--no-cache-dir", "-r", "requirements.txt"]

COPY . . 

RUN ["groupadd", "--gid", "10001", "app"]
RUN ["useradd", "--uid", "10001", "--gid", "app", "--create-home", "--shell", "/usr/sbin/nologin", "app"]

# Quitamos el usuario Root
USER app 

ENTRYPOINT ["python"]

CMD ["main.py"]
