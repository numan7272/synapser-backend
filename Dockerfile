# VERWENDET PYTHON 3.11-SLIM ALS BASIS-IMAGE
FROM python:3.11-slim

# SETZT DAS ARBEITSVERZEICHNIS IM CONTAINER
WORKDIR /app

# KOPIERT DIE ANFORDERUNGEN UND INSTALLIERT SIE
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# KOPIERT DEN GESAMTEN ANWENDUNGSCODE
COPY . .

# -- KORREKTUR FÜR CLOUD RUN --
# Der Container startet jetzt, indem er die main.py direkt ausführt.
# Das Skript liest den von Google Cloud Run vorgegebenen PORT aus der Umgebungsvariable.
CMD ["python", "main.py"]
