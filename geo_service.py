# GEO_SERVICE (BUGFIX - ZIRKULÄRE ABHÄNGIGKEIT)
# - Ruft jetzt zuerst `get_coordinates` auf, bevor der `weather_service`
#   mit den GPS-Daten aufgerufen wird.

import googlemaps
from datetime import datetime, date
import os
from dotenv import load_dotenv
import logging
from typing import Dict, Any

from weather_service import is_bad_weather_forecasted

load_dotenv()
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

if GOOGLE_MAPS_API_KEY:
    gmaps = googlemaps.Client(key=GOOGLE_MAPS_API_KEY)
else:
    logging.warning("GOOGLE_MAPS_API_KEY nicht gefunden. Geo-Funktionen sind deaktiviert.")
    gmaps = None

def get_coordinates(location_name: str) -> dict | None:
    if not gmaps: return None
    try:
        geocode_result = gmaps.geocode(location_name)
        if geocode_result:
            location = geocode_result[0]["geometry"]["location"]
            return {"lat": location["lat"], "lng": location["lng"]}
        else:
            logging.warning(f"Geocoding für '{location_name}' hat kein Ergebnis geliefert.")
            return None
    except Exception as e:
        logging.error(f"FEHLER bei der Geocoding-API-Anfrage: {e}")
        return None

def get_travel_time_minutes(origin: str, destination: str, mode: str = "driving", travel_date: date | None = None) -> Dict[str, Any] | None:
    if not gmaps: return None

    modes_to_try = []
    weather_sensitive_modes = ["walking", "bicycling"]
    
    # --- ANGEPASSTE WETTER-LOGIK ---
    coords = get_coordinates(destination)
    if mode in weather_sensitive_modes and travel_date and coords:
        if is_bad_weather_forecasted(coords['lat'], coords['lng'], travel_date):
            logging.warning(f"Schlechtwetter für '{destination}' am {travel_date} vorhergesagt. Bevorzuge wetterfeste Transportmittel.")
            modes_to_try = ["transit", "driving", mode]
        else:
            fallback_order = ["transit", "walking", "driving"]
            modes_to_try = [mode] + [m for m in fallback_order if m != mode]
    else:
        fallback_order = ["transit", "walking", "driving"]
        modes_to_try = [mode] + [m for m in fallback_order if m != mode]
    # --- ENDE ANPASSUNG ---

    def _fetch_directions(api_mode: str):
        try:
            now = datetime.now()
            directions_result = gmaps.directions(origin, destination, mode=api_mode, departure_time=now)
            if directions_result and directions_result[0]["legs"]:
                duration_in_seconds = directions_result[0]["legs"][0]["duration"]["value"]
                return int(duration_in_seconds / 60)
            return None
        except Exception as e:
            logging.error(f"FEHLER bei der Directions-API-Anfrage ({api_mode}): {e}")
            return None

    for current_mode in modes_to_try:
        logging.info(f"Versuche Route von {origin} nach {destination} mit Modus '{current_mode}'...")
        travel_time = _fetch_directions(current_mode)
        if travel_time is not None:
            logging.info(f"ERFOLG: Route mit '{current_mode}' gefunden. Dauer: {travel_time} Minuten.")
            return {"duration": travel_time, "mode": current_mode}
        else:
            logging.warning(f"FEHLSCHLAG: Keine Route mit '{current_mode}' gefunden.")
    
    logging.error(f"Konnte keine Route von {origin} nach {destination} mit keinem der verfügbaren Modi finden.")
    return None

