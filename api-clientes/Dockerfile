FROM python:3.12-slim

WORKDIR /imagen

COPY api-clientes/requirements.txt . 

RUN pip install -r requirements.txt

COPY api-clientes . 

ENTRYPOINT ["python"]

CMD ["main.py"]