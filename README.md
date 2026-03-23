🚧 Status: Work in Progress. I am currently refining the CP-SAT solver logic and implementing new features.


Synapser Backend - Intelligenter Tagesplaner v2.0.0
Willkommen zum Backend von Synapser, einem intelligenten Tagesplanungs-Assistenten. Dieses Projekt kombiniert mathematische Optimierung mit künstlicher Intelligenz, um dynamische, realitätsnahe und personalisierte Tagespläne zu erstellen.

✨ Kern-Features
KI-gestützte Aufgabenerfassung: Versteht natürliche Sprache, um eine oder mehrere Aufgaben gleichzeitig zu erstellen und zu kategorisieren (z.B. "Plane für morgen ein Meeting um 10 und danach 5 kleine Aufgaben").

Hybrider Planungs-Algorithmus: Nutzt je nach Komplexität des Tages den besten Algorithmus:

Tier 1 (CP-SAT Solver): Findet die mathematisch optimale Lösung für Tage mit wenigen Aufgaben.

Tier 2 (Greedy-Algorithmus): Liefert blitzschnell eine "gute" Lösung für sehr volle Tage, um die Performance zu garantieren.

Geo-Location & Verkehrsdaten: Integriert die Google Maps API, um automatisch Fahrzeiten für Termine an anderen Orten zu berechnen und als feste Blöcke einzuplanen.

Wetter-Integration: Prüft über die Open-Meteo API die Wettervorhersage für wetterabhängige Aufgaben (z.B. "Joggen im Park") und plant diese nur bei guten Bedingungen.

Intelligente Erklärungen: Nutzt Gemini, um die Entscheidungen des Planers in natürlicher Sprache zu erklären ("Ich habe deine wichtigste Aufgabe an den Anfang des Tages gelegt...").

Automations-Hooks: Bietet einen API-Endpunkt, um z.B. die empfohlene Schlafenszeit abzufragen, was die Integration mit externen Systemen wie iOS Shortcuts ermöglicht.

🛠️ Tech Stack
Framework: FastAPI

Datenvalidierung: Pydantic

Optimierungs-Solver: Google OR-Tools (CP-SAT)

Künstliche Intelligenz: Google Gemini API (gemini-2.5-pro)

Geo-Dienste: Google Maps API (Directions & Geocoding)

Wetter-Dienste: Open-Meteo API

Containerisierung: Docker

🚀 Setup & Installation
Folge diesen Schritten, um das Backend lokal zum Laufen zu bringen.

1. Repository klonen
```git clone [https://github.com/numan7272/synapser-backend.git](https://github.com/numan7272/synapser-backend.git)```
```cd synapser-backend```

2. Virtuelle Umgebung erstellen & aktivieren
Es wird dringend empfohlen, eine virtuelle Umgebung zu verwenden.

# Neue Umgebung erstellen (mit Python 3.11+)
```python -m venv .venv```

# Umgebung aktivieren
# Windows:
```.venv\Scripts\activate```
# macOS/Linux:
```# source .venv/bin/activate```

3. API-Schlüssel einrichten
Erstelle eine Datei namens .env im Hauptverzeichnis des Projekts und füge deine API-Schlüssel hinzu.

# .env Datei

# Erforderlich für die KI-Funktionen (Aufgabenerfassung, Erklärungen)
```GEMINI_API_KEY="DEIN_GEMINI_API_SCHLUESSEL"```

# Erforderlich für die Berechnung von Fahrzeiten und die Umwandlung von Orten in Koordinaten
```GOOGLE_MAPS_API_KEY="DEIN_GOOGLE_MAPS_API_SCHLUESSEL"```

4. Abhängigkeiten installieren
Installiere alle notwendigen Python-Pakete.

```pip install -r requirements.txt```

▶️ API starten
Führe diesen Befehl im Terminal aus, um den Server zu starten.

```uvicorn main:app --reload```

Der Server ist jetzt unter http://127.0.0.1:8000 erreichbar.

📚 API-Dokumentation (Swagger UI)
Nach dem Start des Servers kannst du die interaktive API-Dokumentation in deinem Browser öffnen, um alle Endpunkte live zu testen:

http://127.0.0.1:8000/docs
