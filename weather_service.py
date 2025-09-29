# WEATHER_SERVICE (FEATURE 21 - BEREINIGT)
# Diese Version ist produktionsreif und enthält keinen Test-Code mehr.

import requests
from datetime import date
from geo_service import get_coordinates  # Wir nutzen unseren bestehenden Geo-Service

# WMO Wetter-Codes, die als "schlechtes Wetter" für Outdoor-Aktivitäten gelten
# Siehe: https://www.nodc.noaa.gov/archive/arc0021/0002199/1.1/data/0-data/HTML/WMO-CODE/WMO4677.HTM
BAD_WEATHER_CODES = {
    51,
    53,
    55,  # Nieselregen
    61,
    63,
    65,  # Regen
    66,
    67,  # Gefrierender Regen
    71,
    73,
    75,  # Schneefall
    80,
    81,
    82,  # Regenschauer
    85,
    86,  # Schneeschauer
    95,
    96,
    99,  # Gewitter
}


def is_bad_weather_forecasted(location: str, target_date: date) -> bool:
    """
    Prüft die Wettervorhersage für einen bestimmten Ort und ein Datum mit Open-Meteo
    und gibt True zurück, wenn schlechtes Wetter vorhergesagt wird.
    """
    coords = get_coordinates(location)
    if not coords:
        print(
            f"WARNUNG: Koordinaten für '{location}' konnten nicht gefunden werden. Wetter-Check übersprungen."
        )
        return False

    lat, lon = coords["lat"], coords["lng"]
    date_str = target_date.strftime("%Y-%m-%d")

    # API-Endpunkt für die Wettervorhersage
    url = f"https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "weather_code",
        "timezone": "Europe/Berlin",
        "start_date": date_str,
        "end_date": date_str,
    }

    try:
        response = requests.get(url, params=params)
        response.raise_for_status()  # Löst einen Fehler bei schlechtem Statuscode aus
        data = response.json()

        # Extrahiere den Wetter-Code für den Zielt-Tag
        if (
            "daily" in data
            and "weather_code" in data["daily"]
            and data["daily"]["weather_code"]
        ):
            weather_code = data["daily"]["weather_code"][0]
            print(
                f"INFO: Wetter-Check (Open-Meteo) für '{location}' am {date_str}: WMO-Code {weather_code}"
            )
            return weather_code in BAD_WEATHER_CODES
        else:
            print(
                f"WARNUNG: Keine Wetter-Code-Daten in der API-Antwort für {location}."
            )
            return False

    except requests.RequestException as e:
        print(f"FEHLER: API-Anfrage an Open-Meteo fehlgeschlagen: {e}")
        return False  # Im Zweifelsfall annehmen, dass das Wetter gut ist
