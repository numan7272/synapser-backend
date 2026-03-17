FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Cloud Run setzt die PORT Umgebungsvariable automatisch.
# main.py liest diese aus und startet uvicorn auf dem richtigen Port.
CMD ["python", "main.py"]
