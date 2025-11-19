FROM python:3.8-slim

WORKDIR /app

COPY surtidor/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY surtidor/app /app
COPY surtidor/templates /app/templates
COPY surtidor/static /app/static
COPY shared /app/shared

CMD ["python", "main.py"]
