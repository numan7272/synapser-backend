# GEO_SERVICE (ASYNC WRAPPER UPDATE)
# - Nutzt `asyncio.to_thread`, um die blockierende Google Maps Library
#   non-blocking zu machen.
# - Aktualisierte Logik für asynchrone Wetter-Checks.

import googlemaps
from datetime import date
import os
from dotenv import load_dotenv
import logging
import asyncio
from weather_service import is_bad_weather_forecasted

# API-Schlüssel laden
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

if GOOGLE_API_KEY:
    gmaps = googlemaps.Client(key=GOOGLE_API_KEY)
else:
    logging.warning("GOOGLE_API_KEY nicht gefunden. Geo-Funktionen sind deaktiviert.")
    gmaps = None

WEATHER_SENSITIVE_MODES = {"walking", "bicycling"}

async def get_coordinates(location_name: str) -> dict | None:
    """Asynchroner Wrapper für Geocoding."""
    if not gmaps:
        return None
    try:
        # Der blockierende Aufruf wird in einen Thread ausgelagert
        geocode_result = await asyncio.to_thread(gmaps.geocode, location_name)
        
        if geocode_result:
            location = geocode_result[0]["geometry"]["location"]
            return {"lat": location["lat"], "lng": location["lng"]}
        else:
            logging.warning(f"Geocoding für '{location_name}' hat kein Ergebnis geliefert.")
            return None
    except Exception as e:
        logging.error(f"FEHLER bei der Geocoding-API-Anfrage: {e}")
        return None

async def get_travel_time_minutes(origin: str, destination: str, mode: str = "driving", travel_date: date | None = None) -> dict | None:
    """
    Berechnet asynchron die Fahrzeit.
    """
    if not gmaps:
        return None

    final_mode = mode

    # --- Async Wetter-Anpassung ---
    if travel_date and mode in WEATHER_SENSITIVE_MODES:
        # Hier warten wir jetzt asynchron auf die Koordinaten
        coords = await get_coordinates(destination)
        if coords:
            # Und hier warten wir asynchron auf das Wetter
            is_bad = await is_bad_weather_forecasted(coords['lat'], coords['lng'], travel_date)
            if is_bad:
                logging.warning(f"Schlechtes Wetter für '{mode}' am {travel_date}. Suche Alternativen.")
                final_mode = "transit"
    
    # --- Mehrstufige Fallback-Logik ---
    modes_to_try = [final_mode]
    if final_mode != "transit": modes_to_try.append("transit")
    if final_mode != "walking": modes_to_try.append("walking")
    if final_mode != "driving": modes_to_try.append("driving")
    
    unique_modes_to_try = list(dict.fromkeys(modes_to_try))

    for api_mode in unique_modes_to_try:
        try:
            # Der blockierende Directions-Aufruf wird in einen Thread ausgelagert
            directions_result = await asyncio.to_thread(
                gmaps.directions, 
                origin, 
                destination, 
                mode=api_mode
            )
            
            if directions_result:
                duration_seconds = directions_result[0]["legs"][0].get("duration_in_traffic", {}).get("value")
                if not duration_seconds:
                    duration_seconds = directions_result[0]["legs"][0]["duration"]["value"]
                
                duration_minutes = int(duration_seconds / 60)
                logging.info(f"Route: {origin}->{destination} ({api_mode}): {duration_minutes} min.")
                return {"duration": duration_minutes, "mode": api_mode}
        except Exception as e:
            logging.warning(f"Route für Modus '{api_mode}' Fehler: {e}")
            continue
