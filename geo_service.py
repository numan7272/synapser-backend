# GEO_SERVICE (ASYNC + CACHING + CLEAN)
# - Nutzt asyncio.to_thread für Non-Blocking I/O.
# - Integriert cache_service für API-Optimierung.

import googlemaps
from datetime import date
import os
from dotenv import load_dotenv
import logging
import asyncio
from weather_service import is_bad_weather_forecasted
from cache_service import cache, TTL_GEO_COORDS, TTL_GEO_ROUTE

load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

if GOOGLE_API_KEY:
    gmaps = googlemaps.Client(key=GOOGLE_API_KEY)
else:
    logging.warning("GOOGLE_API_KEY nicht gefunden. Geo-Funktionen sind deaktiviert.")
    gmaps = None

WEATHER_SENSITIVE_MODES = {"walking", "bicycling"}

async def get_coordinates(location_name: str) -> dict | None:
    if not gmaps:
        return None

    cache_key = f"coords:{location_name.lower().strip()}"
    cached_coords = cache.get(cache_key)
    if cached_coords:
        return cached_coords

    try:
        geocode_result = await asyncio.to_thread(gmaps.geocode, location_name)
        
        if geocode_result:
            location = geocode_result[0]["geometry"]["location"]
            result = {"lat": location["lat"], "lng": location["lng"]}
            cache.set(cache_key, result, TTL_GEO_COORDS)
            return result
        else:
            logging.warning(f"Geocoding für '{location_name}' hat kein Ergebnis geliefert.")
            return None
    except Exception as e:
        logging.error(f"FEHLER bei der Geocoding-API-Anfrage: {e}")
        return None

async def get_travel_time_minutes(origin: str, destination: str, mode: str = "driving", travel_date: date | None = None) -> dict | None:
    if not gmaps:
        return None

    final_mode = mode

    if travel_date and mode in WEATHER_SENSITIVE_MODES:
        coords = await get_coordinates(destination)
        if coords:
            is_bad = await is_bad_weather_forecasted(coords['lat'], coords['lng'], travel_date)
            if is_bad:
                logging.warning(f"Schlechtes Wetter für '{mode}' am {travel_date}. Suche Alternativen.")
                final_mode = "transit"
    
    cache_key_request = f"route:{origin.lower().strip()}-{destination.lower().strip()}-{final_mode}"
    cached_route = cache.get(cache_key_request)
    if cached_route:
        return cached_route

    modes_to_try = [final_mode]
    if final_mode != "transit": modes_to_try.append("transit")
    if final_mode != "walking": modes_to_try.append("walking")
    if final_mode != "driving": modes_to_try.append("driving")
    
    unique_modes_to_try = list(dict.fromkeys(modes_to_try))

    for api_mode in unique_modes_to_try:
        try:
            mode_cache_key = f"route:{origin.lower().strip()}-{destination.lower().strip()}-{api_mode}"
            cached_mode = cache.get(mode_cache_key)
            if cached_mode:
                 return cached_mode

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
                result = {"duration": duration_minutes, "mode": api_mode}
                
                logging.info(f"Route (API): {origin}->{destination} ({api_mode}): {duration_minutes} min.")
                cache.set(mode_cache_key, result, TTL_GEO_ROUTE)
                return result
        except Exception as e:
            logging.warning(f"Route für Modus '{api_mode}' Fehler: {e}")
            continue

    return None