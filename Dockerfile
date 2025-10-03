# Dockerfile für Synapser Backend v2.0.0

# 1. Wähle ein offizielles Python-Basis-Image
FROM python:3.11-slim

# 2. Setze das Arbeitsverzeichnis im Container
WORKDIR /app

# 3. Kopiere die Abhängigkeits-Datei und installiere die Pakete
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Kopiere den gesamten restlichen Anwendungs-Code
COPY . .

# 5. Gib den Port frei, auf dem die App laufen wird
EXPOSE 8000

# 6. Der Befehl, um die Anwendung zu starten, wenn der Container läuft
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
=======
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