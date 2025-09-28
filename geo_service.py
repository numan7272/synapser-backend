# GEO_SERVICE (FEATURE 21 - VOLLSTÄNDIG)
# Diese Version enthält jetzt BEIDE notwendigen Funktionen:
# 1. get_coordinates: Wandelt einen Ortsnamen in Lat/Lon um (NEU).
# 2. get_travel_time_minutes: Berechnet die Fahrzeit zwischen zwei Orten.

import googlemaps
from datetime import datetime
import os
from dotenv import load_dotenv

# Lade die API-Schlüssel sicher aus der .env Datei
load_dotenv()
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

# Initialisiere den Google Maps Client
if GOOGLE_MAPS_API_KEY:
    gmaps = googlemaps.Client(key=GOOGLE_MAPS_API_KEY)
else:
    print("WARNUNG: GOOGLE_MAPS_API_KEY nicht gefunden. Geo-Funktionen sind deaktiviert.")
    gmaps = None

def get_coordinates(location_name: str) -> dict | None:
    """
    Wandelt einen Ortsnamen (z.B. "Hamburg, Deutschland") in geografische
    Koordinaten um, die für Wetter-APIs benötigt werden.
    """
    if not gmaps:
        return None
        
    try:
        geocode_result = gmaps.geocode(location_name)
        if geocode_result:
            location = geocode_result[0]['geometry']['location']
            return {'lat': location['lat'], 'lng': location['lng']}
        else:
            print(f"WARNUNG: Geocoding für '{location_name}' hat kein Ergebnis geliefert.")
            return None
    except Exception as e:
        print(f"FEHLER bei der Geocoding-API-Anfrage: {e}")
        return None


def get_travel_time_minutes(origin: str, destination: str) -> int | None:
    """
    Berechnet die Fahrzeit in Minuten zwischen zwei Orten unter Berücksichtigung
    des aktuellen Verkehrs.
    """
    if not gmaps:
        return None

    try:
        now = datetime.now()
        directions_result = gmaps.directions(origin,
                                             destination,
                                             mode="driving",
                                             departure_time=now,
                                             traffic_model="best_guess")

        if directions_result:
            # Extrahiere die Fahrzeit in Sekunden aus dem ersten Routenvorschlag
            duration_in_seconds = directions_result[0]['legs'][0]['duration_in_traffic']['value']
            duration_in_minutes = int(duration_in_seconds / 60)
            print(f"INFO: Berechnete Fahrzeit von {origin} nach {destination}: {duration_in_minutes} Minuten.")
            return duration_in_minutes
        else:
            return None
    except Exception as e:
        print(f"FEHLER bei der Directions-API-Anfrage: {e}")
        return None
