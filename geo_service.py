# GEO_SERVICE (MIT VERKEHRSMITTEL-UNTERSCHEIDUNG)
# - 'get_travel_time_minutes' akzeptiert jetzt einen 'mode'-Parameter.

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
    Wandelt einen Ortsnamen in geografische Koordinaten um.
    """
    if not gmaps:
        return None
    try:
        geocode_result = gmaps.geocode(location_name)
        if geocode_result:
            location = geocode_result[0]['geometry']['location']
            return {'lat': location['lat'], 'lng': location['lng']}
        return None
    except Exception as e:
        print(f"FEHLER bei der Geocoding-API-Anfrage: {e}")
        return None


def get_travel_time_minutes(origin: str, destination: str, mode: str = "driving") -> int | None:
    """
    Berechnet die Fahrzeit in Minuten und akzeptiert jetzt ein Verkehrsmittel.
    Mögliche Modi: "driving", "walking", "bicycling", "transit".
    """
    if not gmaps:
        return None

    try:
        now = datetime.now()
        # Der 'mode' wird direkt an die API übergeben
        directions_result = gmaps.directions(origin,
                                             destination,
                                             mode=mode,
                                             departure_time=now,
                                             traffic_model="best_guess")

        if directions_result:
            # Für 'driving' nutzen wir die Zeit im Verkehr, für andere die Standarddauer
            leg = directions_result[0]['legs'][0]
            duration_key = 'duration_in_traffic' if mode == 'driving' and 'duration_in_traffic' in leg else 'duration'
            
            duration_in_seconds = leg[duration_key]['value']
            duration_in_minutes = int(duration_in_seconds / 60)
            print(f"INFO: Berechnete Reisezeit von {origin} nach {destination} via {mode}: {duration_in_minutes} Minuten.")
            return duration_in_minutes
        else:
            return None
    except Exception as e:
        print(f"FEHLER bei der Directions-API-Anfrage ({mode}): {e}")
        return None

