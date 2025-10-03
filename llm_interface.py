# LLM INTERFACE (FINAL - KONSOLIDIERT)
# - Verwendet jetzt den universellen GOOGLE_API_KEY.
# - Enthält die robuste Logik zur Erkennung von wiederkehrenden und einzelnen festen Terminen.
# - Enthält die Logik zur Erkennung von relativen Zeitangaben ("morgen").
# - Enthält die personalisierte Konfliktlösungs-Funktion.

import google.generativeai as genai
import os
from dotenv import load_dotenv
import json
from models import (
    Event, ScheduledSlot, UserProfile, TransportationMode,
    TaskType, ResolutionSuggestion, ConflictInfo
)
from typing import List, Dict, Any
import uuid
import logging
from datetime import datetime, timedelta, time

# Importiert für die Bildverarbeitung
import io
from PIL import Image

# API-Schlüssel laden (ANGEPASST)
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GOOGLE_API_KEY)


def _resolve_dates_from_intent(intent: Dict[str, Any], date_context: str) -> List[datetime]:
    """
    Berechnet die exakten Datumsangaben für wiederkehrende oder explizit datierte Aufgaben,
    unter Berücksichtigung eines relativen Kontextes wie "morgen".
    """
    dates = []
    today = datetime.now()
    base_date = today
    if date_context == "morgen":
        base_date = today + timedelta(days=1)
    elif date_context == "übermorgen":
        base_date = today + timedelta(days=2)

    time_str = intent.get("time")
    event_time = time.fromisoformat(time_str) if time_str else time(10, 0)
    weekdays = intent.get("weekdays")
    time_period = intent.get("time_period")

    if time_period == "next_week" and weekdays:
        start_of_next_week = today + timedelta(days=-today.weekday(), weeks=1)
        weekday_map = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}
        for day_name in weekdays:
            target_weekday = weekday_map.get(day_name.lower())
            if target_weekday is not None:
                event_date = start_of_next_week + timedelta(days=target_weekday)
                dates.append(datetime.combine(event_date.date(), event_time))
    
    elif not dates and intent.get("date"):
         try:
            event_date = datetime.fromisoformat(intent["date"])
            dates.append(datetime.combine(event_date.date(), event_time))
         except (ValueError, TypeError):
            pass

    # Fallback für relative Daten ohne Wiederholung (z.B. "morgen 11 Uhr")
    if not dates and date_context in ["heute", "morgen", "übermorgen"]:
        dates.append(datetime.combine(base_date.date(), event_time))

    return dates

async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> Dict[str, Any]:
    """
    Analysiert den Intent des Nutzers und erstellt Event-Objekte.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')
    system_prompt = f"""
    Du bist ein API-Assistent, der Text in ein JSON-Objekt umwandelt.

    **REGELN (EXAKT EINHALTEN):**
    1. Wenn ein Wochentag UND eine Uhrzeit genannt werden -> `is_recurring: true`.
    2. Wenn ein explizites Datum (z.B. "6. Oktober") ODER ein relatives Datum ("morgen", "heute") UND eine Uhrzeit genannt werden -> `is_single_fixed_event: true`.
    3. Sonst -> `is_recurring: false` und `is_single_fixed_event: false`.

    **STRUKTUR:**
    - `name` (string): Name der Aktivität.
    - `duration_minutes` (integer): Dauer in Minuten.
    - `is_recurring` (boolean): Siehe Regel 1.
    - `is_single_fixed_event` (boolean): Siehe Regel 2.
    - `time` (string | null): Uhrzeit als 'HH:MM'.
    - `date` (string | null): Explizites Datum als 'YYYY-MM-DD'.
    - `date_context` (string | null): 'heute', 'morgen', 'übermorgen'.
    - `weekdays` (list[string] | null): Liste der Wochentage.
    - `time_period` (string | null): 'next_week' etc.
    - `required_location` (string | null): Ein Ort, falls genannt.
    - `transportation_mode` (string | null): 'driving', 'walking', 'bicycling', 'transit', falls genannt.
    - `is_weather_dependent` (boolean): `true` bei Outdoor-Aktivitäten.
    """
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        response = await model.generate_content_async(full_prompt, generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        intent = json.loads(raw_json_text)
        events = []
        
        is_recurring = intent.get("is_recurring", False)
        is_single_fixed = intent.get("is_single_fixed_event", False)

        if is_recurring or is_single_fixed:
            resolved_dates = _resolve_dates_from_intent(intent, intent.get("date_context"))
            if not resolved_dates:
                 return {"success": False, "events": [], "error": "Für einen festen Termin konnten keine validen Daten berechnet werden."}
            for date in resolved_dates:
                events.append(Event(
                    id=f"llm-event-{uuid.uuid4()}",
                    name=intent.get("name") or "Unbenannter Termin",
                    type=TaskType.APPOINTMENT,
                    duration_minutes=intent.get("duration_minutes") or 60,
                    fixed_start_time=date,
                    required_location=intent.get("required_location"),
                    transportation_mode=intent.get("transportation_mode"),
                    is_weather_dependent=intent.get("is_weather_dependent", False)
                ))
        else:
            planning_start_offset = 0
            today = datetime.now()
            if intent.get("time_period") == "next_week":
                start_of_next_week = today + timedelta(days=-today.weekday(), weeks=1)
                planning_start_offset = (start_of_next_week.date() - today.date()).days
            
            events.append(Event(
                id=f"llm-event-{uuid.uuid4()}",
                name=intent.get("name") or "Unbenannte Aufgabe",
                type=TaskType.TASK,
                duration_minutes=intent.get("duration_minutes") or 60,
                planning_window_start_day=planning_start_offset,
                required_location=intent.get("required_location"),
                transportation_mode=intent.get("transportation_mode"),
                is_weather_dependent=intent.get("is_weather_dependent", False)
            ))
        
        return {"success": True, "events": events, "error": None}

    except Exception as e:
        logging.error(f"Fehler bei der Gemini Analyse: {e}\nRohe Antwort: {raw_json_text}")
        return {"success": False, "events": [], "error": str(e)}

async def parse_schedule_from_file(file_contents: bytes) -> List[Event]:
    # Placeholder for file parsing logic
    return []

async def generate_schedule_explanation(schedule: List[ScheduledSlot], user_request: str = "", profile: UserProfile | None = None) -> str:
    model = genai.GenerativeModel('gemini-2.5-flash')
    schedule_str = "\n".join([f"- {s.name}: {s.start_time.strftime('%Y-%m-%d %H:%M')} - {s.end_time.strftime('%H:%M')}" for s in schedule])
    context = ""
    if profile and profile.occupation:
        context = f"Der Nutzer ist von Beruf {profile.occupation}. Sprich ihn/sie entsprechend persönlich und im passenden Ton an."

    prompt = f"""
    Du bist Synapser, ein freundlicher und proaktiver Planungsassistent.
    {context}
    Der Nutzer wollte hinzufügen: '{user_request}'
    Der finale, optimierte Plan ist:
    {schedule_str}

    **Deine Aufgabe:**
    1.  **Zusammenfassung (1-2 Sätze):** Fasse die wichtigste Entscheidung zusammen, die du getroffen hast (z.B. "Dein Lauftraining wurde wegen Regen auf den Nachmittag verlegt.").
    2.  **Erklärung (2-3 Sätze):** Erkläre kurz und nachvollziehbar, WARUM du diese Entscheidung getroffen hast. Beziehe dich dabei auf den Nutzerkontext (Beruf, Anfrage, Wetter, etc.).
    3.  **Ton:** Sei ermutigend, persönlich und professionell.
    """
    try:
        response = await model.generate_content_async(prompt)
        return response.text
    except Exception as e:
        logging.error(f"Fehler bei der Erklärungs-Generierung: {e}")
        return "Hier ist dein optimierter Plan!"

async def generate_conflict_resolution_suggestions(conflicting_events: List[Event], newly_requested_task: str, profile: UserProfile) -> List[ResolutionSuggestion]:
    model = genai.GenerativeModel('gemini-2.5-flash')
    conflict_str = "\n".join([f"- '{e.name}' am {e.fixed_start_time.strftime('%Y-%m-%d %H:%M') if e.fixed_start_time else 'Unbekannt'}" for e in conflicting_events])
    
    system_prompt = f"""
    Du bist ein intelligenter Konfliktlöser für einen Terminkalender.
    Der Nutzer (Beruf: {profile.occupation or 'N/A'}) wollte folgende Aufgabe hinzufügen: '{newly_requested_task}'
    Das hat zu einem Konflikt mit diesen bestehenden Terminen geführt:
    {conflict_str}

    **Deine Aufgabe:**
    Generiere eine JSON-Liste mit 2-3 kreativen und sinnvollen Lösungsvorschlägen.
    Deine Antwort MUSS eine valide JSON-Liste sein, die dem `ResolutionSuggestion`-Modell entspricht.

    **Struktur für jedes Objekt:**
    - `suggestion_text` (string): Eine für den Nutzer lesbare Beschreibung (z.B. "Verschiebe 'Team-Meeting' auf 15:00 Uhr.").
    - `action` (string): Der Aktionstyp. Aktuell wird nur 'reschedule_event' unterstützt.
    - `payload` (dict):
        - `event_id` (string): Die ID des Events, das verschoben werden soll.
        - `new_start_time` (string): Die neue Startzeit im Format 'YYYY-MM-DDTHH:MM:SS'.

    **Beispiel-Antwort:**
    [
      {{
        "suggestion_text": "Verschiebe den 'Wichtigen Team-Call' auf 15:30 Uhr, um Platz zu schaffen.",
        "action": "reschedule_event",
        "payload": {{
          "event_id": "fix-1",
          "new_start_time": "2025-10-06T15:30:00"
        }}
      }}
    ]
    """
    try:
        response = await model.generate_content_async(system_prompt, generation_config={"response_mime_type": "application/json"})
        suggestions_data = json.loads(response.text)
        validated_suggestions = [ResolutionSuggestion(**data) for data in suggestions_data]
        return validated_suggestions
    except Exception as e:
        logging.error(f"Fehler bei der Generierung von Lösungsvorschlägen: {e}")
        # Fallback-Vorschlag
        return [
            ResolutionSuggestion(
                suggestion_text="Versuche, die Aufgabe manuell zu einer anderen Zeit hinzuzufügen.",
                action="show_manual_entry",
                payload={}
            )
        ]

