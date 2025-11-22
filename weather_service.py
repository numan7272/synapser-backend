# WEATHER_SERVICE (ASYNC + CACHING)
# - Nutzt `cache_service`, um unnötige API-Calls zu vermeiden.

import httpx
from datetime import date
import logging
from cache_service import cache, TTL_WEATHER

# WMO Wetter-Codes, die als "schlechtes Wetter" für Outdoor-Aktivitäten gelten
BAD_WEATHER_CODES = { 51, 53, 55, 61, 63, 65, 66, 67, 71, 73, 75, 80, 81, 82, 85, 86, 95, 96, 99 }

async def is_bad_weather_forecasted(lat: float, lon: float, target_date: date) -> bool:
    """
    Prüft asynchron die Wettervorhersage mit Caching.
    """
    date_str = target_date.strftime("%Y-%m-%d")
    
    # 1. Cache prüfen
    # Wir runden Koordinaten auf 2 Dezimalstellen für den Cache-Key, um Trefferwahrscheinlichkeit zu erhöhen
    lat_rounded = round(lat, 2)
    lon_rounded = round(lon, 2)
    cache_key = f"weather:{lat_rounded}-{lon_rounded}-{date_str}"
    
    cached_weather = cache.get(cache_key)
    if cached_weather is not None: # Kann True oder False sein
        logging.info(f"[WeatherService] Cache HIT: {cache_key} -> {cached_weather}")
        return cached_weather

    logging.info(f"[WeatherService] Cache MISS: {cache_key}. Frage Open-Meteo...")

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "weather_code",
        "timezone": "Europe/Berlin",
        "start_date": date_str,
        "end_date": date_str,
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, timeout=5.0)
            response.raise_for_status()
            data = response.json()

        result = False
        if "daily" in data and "weather_code" in data["daily"] and data["daily"]["weather_code"]:
            weather_code = data["daily"]["weather_code"][0]
            logging.info(f"Wetter-Check für ({lat}, {lon}) am {date_str}: WMO-Code {weather_code}")
            result = weather_code in BAD_WEATHER_CODES
        else:
            logging.warning(f"Keine Wetter-Code-Daten in der API-Antwort für ({lat}, {lon}).")
        
        # 2. Ergebnis speichern
        cache.set(cache_key, result, TTL_WEATHER)
        return result

    except httpx.RequestError as e:
        logging.error(f"FEHLER: Netzwerkfehler bei Open-Meteo Anfrage: {e}")
        return False
    except httpx.HTTPStatusError as e:
        logging.error(f"FEHLER: Open-Meteo lieferte Fehlerstatus: {e}")
        return False