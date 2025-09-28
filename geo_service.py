import googlemaps
from datetime import datetime
import os
from dotenv import load_dotenv

# Lade die Umgebungsvariablen aus der .env Datei
load_dotenv()

# =========================================================
# 1. INITIALISIERUNG DES GOOGLE MAPS CLIENTS
# =========================================================
# Liest den API-Schlüssel aus der .env-Datei.
# Wenn der Schlüssel nicht gefunden wird, wird der Dienst nicht initialisiert.
API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")
gmaps_client = None
if API_KEY:
    gmaps_client = googlemaps.Client(key=API_KEY)
else:
    print("WARNUNG: GOOGLE_MAPS_API_KEY nicht in .env gefunden. Geo-Service ist deaktiviert.")

# =========================================================
# 2. HAUPTFUNKTION ZUR BERECHNUNG DER FAHRTZEIT
# =========================================================

def get_travel_time_minutes(origin: str, destination: str) -> int | None:
    """
    Berechnet die Fahrzeit zwischen zwei Orten in Minuten unter Berücksichtigung
    des aktuellen Verkehrs.

    Args:
        origin (str): Die Startadresse (z.B. "Zuhause").
        destination (str): Die Zieladresse (z.B. "Zahnarztpraxis Dr. Schmidt, Hamburg").

    Returns:
        int | None: Die geschätzte Fahrzeit in Minuten oder None bei einem Fehler.
    """
    # Sicherheitsprüfung: Funktion sofort beenden, wenn der Client nicht initialisiert wurde.
    if not gmaps_client:
        print("Fehler: Google Maps Client nicht initialisiert. API-Schlüssel fehlt.")
        return None

    try:
        # Aktuelle Zeit für die Routenberechnung verwenden
        now = datetime.now()

        # API-Aufruf an die Google Directions API
        directions_result = gmaps_client.directions(
            origin,
            destination,
            mode="driving",
            departure_time=now,
            traffic_model="best_guess"  # Berücksichtigt aktuelle und historische Verkehrsdaten
        )

        # Überprüfen, ob eine Route gefunden wurde
        if not directions_result or not directions_result[0]['legs']:
            print(f"Fehler: Keine Route von {origin} nach {destination} gefunden.")
            return None

        # Die Dauer aus dem ersten Teil der Route extrahieren
        # Die API gibt die Dauer in Sekunden zurück, wir rechnen sie in Minuten um.
        duration_seconds = directions_result[0]['legs'][0]['duration_in_traffic']['value']
        duration_minutes = round(duration_seconds / 60)

        print(f"INFO: Berechnete Fahrzeit von {origin} nach {destination}: {duration_minutes} Minuten.")
        return duration_minutes

    except googlemaps.exceptions.ApiError as e:
        # Fängt spezifische Fehler der Google Maps API ab (z.B. ungültiger Schlüssel)
        print(f"Google Maps API Fehler: {e}")
        return None
    except Exception as e:
        # Fängt alle anderen Fehler ab (z.B. Netzwerkprobleme)
        print(f"Ein unerwarteter Fehler im Geo-Service ist aufgetreten: {e}")
        return None

# =========================================================
# 3. STANDALONE-TESTBLOCK
# =========================================================
# Dieser Code wird nur ausgeführt, wenn Sie die Datei direkt mit 'python geo_service.py' starten.
if __name__ == "__main__":
    print("--- Führe Standalone-Test für Geo-Service aus ---")
    
    # Test-Adressen (können Sie nach Belieben ändern)
    test_origin = "Kiel, Deutschland"
    test_destination = "Frankfurt, Deutschland"
    
    # Funktion aufrufen
    travel_time = get_travel_time_minutes(test_origin, test_destination)
    
    # Ergebnis ausgeben
    if travel_time is not None:
        print(f"\nERFOLG: Die geschätzte Fahrzeit beträgt {travel_time} Minuten.")
    else:
        print("\nFEHLER: Die Fahrzeit konnte nicht berechnet werden. Prüfen Sie den API-Schlüssel und die Fehlermeldungen oben.")
    
    print("--- Test beendet ---")