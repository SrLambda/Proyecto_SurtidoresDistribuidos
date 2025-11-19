FROM python:3.8-slim

WORKDIR /app

COPY distributor/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY distributor/app /app
COPY distributor/templates /app/templates
COPY distributor/static /app/static
COPY shared /app/shared

CMD ["python", "main.py"]
