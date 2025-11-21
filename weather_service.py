# WEATHER_SERVICE (ASYNC UPDATE)
# - Verwendet jetzt `httpx` für asynchrone API-Aufrufe.
# - Verhindert das Blockieren des Servers während der Wetterabfrage.

import httpx
from datetime import date
import logging

# WMO Wetter-Codes, die als "schlechtes Wetter" für Outdoor-Aktivitäten gelten
BAD_WEATHER_CODES = { 51, 53, 55, 61, 63, 65, 66, 67, 71, 73, 75, 80, 81, 82, 85, 86, 95, 96, 99 }

async def is_bad_weather_forecasted(lat: float, lon: float, target_date: date) -> bool:
    """
    Prüft asynchron die Wettervorhersage für gegebene Koordinaten und ein Datum.
    """
    date_str = target_date.strftime("%Y-%m-%d")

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

        if "daily" in data and "weather_code" in data["daily"] and data["daily"]["weather_code"]:
            weather_code = data["daily"]["weather_code"][0]
            logging.info(f"Wetter-Check für ({lat}, {lon}) am {date_str}: WMO-Code {weather_code}")
            return weather_code in BAD_WEATHER_CODES
        else:
            logging.warning(f"Keine Wetter-Code-Daten in der API-Antwort für ({lat}, {lon}).")
            return False

    except httpx.RequestError as e:
        logging.error(f"FEHLER: Netzwerkfehler bei Open-Meteo Anfrage: {e}")
        return False
    except httpx.HTTPStatusError as e:
        logging.error(f"FEHLER: Open-Meteo lieferte Fehlerstatus: {e}")
        return False