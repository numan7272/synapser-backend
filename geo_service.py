# GEO_SERVICE (FINAL - KONSOLIDIERT)
# - Verwendet jetzt den universellen GOOGLE_API_KEY.
# - Enthält die intelligente, mehrstufige Fallback-Logik für Transportmittel.
# - Enthält die proaktive Wetter-Prüfung, die Transportmittel bei schlechtem Wetter anpasst.

import googlemaps
from datetime import date
import os
from dotenv import load_dotenv
import logging
from weather_service import is_bad_weather_forecasted # Import beibehalten

# API-Schlüssel laden (ANGEPASST)
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# Initialisiere den Google Maps Client
if GOOGLE_API_KEY:
    gmaps = googlemaps.Client(key=GOOGLE_API_KEY)
else:
    logging.warning("GOOGLE_API_KEY nicht gefunden. Geo-Funktionen sind deaktiviert.")
    gmaps = None

# Definiert wetterabhängige Transportmittel
WEATHER_SENSITIVE_MODES = {"walking", "bicycling"}


def get_coordinates(location_name: str) -> dict | None:
    """Wandelt einen Ortsnamen in geografische Koordinaten um."""
    if not gmaps:
        return None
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


def get_travel_time_minutes(origin: str, destination: str, mode: str = "driving", travel_date: date | None = None) -> dict | None:
    """
    Berechnet die Fahrzeit und den Modus. Beinhaltet Wetter-Check und mehrstufiges Fallback.
    """
    if not gmaps:
        return None

    final_mode = mode

    # --- Intelligente Wetter-Anpassung ---
    if travel_date and mode in WEATHER_SENSITIVE_MODES:
        coords = get_coordinates(destination)
        if coords and is_bad_weather_forecasted(coords['lat'], coords['lng'], travel_date):
            logging.warning(f"Schlechtes Wetter für '{mode}' am {travel_date} vorhergesagt. Suche nach Alternativen.")
            # Bei schlechtem Wetter ist die erste Alternative der ÖPNV
            final_mode = "transit"
    
    # --- Mehrstufige Fallback-Logik ---
    # Reihenfolge: Gewählter Modus -> ÖPNV -> Zu Fuß -> Auto
    modes_to_try = [final_mode]
    if final_mode != "transit": modes_to_try.append("transit")
    if final_mode != "walking": modes_to_try.append("walking")
    if final_mode != "driving": modes_to_try.append("driving")
    
    # Entferne Duplikate
    unique_modes_to_try = list(dict.fromkeys(modes_to_try))

    for api_mode in unique_modes_to_try:
        try:
            directions_result = gmaps.directions(origin, destination, mode=api_mode)
            if directions_result:
                # 'duration_in_traffic' ist nur für 'driving' verfügbar. Wir nehmen einen sicheren Fallback.
                duration_seconds = directions_result[0]["legs"][0].get("duration_in_traffic", {}).get("value")
                if not duration_seconds:
                    duration_seconds = directions_result[0]["legs"][0]["duration"]["value"]
                
                duration_minutes = int(duration_seconds / 60)
                logging.info(f"Route gefunden: {origin}->{destination} mit '{api_mode}' dauert {duration_minutes} min.")
                return {"duration": duration_minutes, "mode": api_mode}
        except Exception as e:
            logging.warning(f"Route für Modus '{api_mode}' nicht gefunden oder Fehler: {e}")
            continue # Versuche den nächsten Modus in der Liste

    logging.error(f"Konnte keine Route von {origin} nach {destination} mit keinem verfügbaren Modus finden.")
    return None

