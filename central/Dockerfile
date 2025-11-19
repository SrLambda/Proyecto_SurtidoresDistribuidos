FROM python:3.8-slim

WORKDIR /app

COPY central/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY central/app /app
COPY central/templates /app/templates
COPY central/static /app/static
COPY shared /app/shared

CMD ["python", "main.py"]
