FROM python:3.12-slim

WORKDIR /imagen

COPY requirements.txt . 

RUN pip install --no-cache-dir -r requirements.txt

COPY . . 

# Quitamos el usuario Root
USER app 

ENTRYPOINT ["python"]

CMD ["main.py"]