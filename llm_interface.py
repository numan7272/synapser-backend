# LLM INTERFACE (FEATURE - PLANUNGSFENSTER)
# - Die `parse_task_with_gemini`-Funktion berechnet jetzt den Start-Offset für
#   Zeiträume wie "nächste Woche" und speichert ihn im neuen `planning_window_start_day`-Feld.

import google.generativeai as genai
import os
from dotenv import load_dotenv
import json
from models import Event, ScheduledSlot, UserProfile, TransportationMode, TaskType, ResolutionSuggestion, ConflictInfo
from typing import List, Dict, Any
import uuid
import logging
from datetime import datetime, timedelta, time

# Importiert für die Bildverarbeitung
import io
from PIL import Image

# API-Schlüssel laden
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GEMINI_API_KEY)


def _resolve_dates_from_intent(intent: Dict[str, Any]) -> List[datetime]:
    """
    Berechnet die exakten Datumsangaben für wiederkehrende oder explizit datierte Aufgaben.
    """
    dates = []
    today = datetime.now()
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

    return dates


async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> Dict[str, Any]:
    """
    Analysiert den Intent des Nutzers und bereichert flexible Aufgaben
    mit einem Planungsfenster-Offset.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')
    system_prompt = f"""
    Du bist ein API-Assistent, der Text in ein JSON-Objekt umwandelt.

    **STRUKTUR (EXAKT EINHALTEN):**
    - `name` (string): Name der Aktivität.
    - `duration_minutes` (integer): Dauer in Minuten.
    - `priority` (integer | null): Zahl von 1-5.
    - `preferred_time_block` (string | null): 'morning', 'afternoon', 'evening'.
    - `is_recurring` (boolean): `true`, wenn Wörter wie 'jeden', 'wöchentlich' vorkommen. Sonst `false`.
    - `time_period` (string | null): 'next_week' etc.
    - `weekdays` (list[string] | null): Liste der Wochentage.
    - `date` (string | null): Ein explizites Datum als 'YYYY-MM-DD'.

    **BEISPIELE:**
    1. Anfrage: "Plane für jeden Montag und Freitag nächste Woche eine Lernsession von 2 Stunden."
       Antwort: {{ "name": "Lernsession", "duration_minutes": 120, "is_recurring": true, "time_period": "next_week", "weekdays": ["Montag", "Freitag"] }}
    2. Anfrage: "Finde nächste Woche 4 Stunden Zeit für die Quartalszahlen, am besten am Vormittag."
       Antwort: {{ "name": "Quartalszahlen vorbereiten", "duration_minutes": 240, "is_recurring": false, "preferred_time_block": "morning", "time_period": "next_week" }}
    """
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        response = await model.generate_content_async(full_prompt, generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        intent = json.loads(raw_json_text)
        events = []
        is_recurring = intent.get("is_recurring", False)

        if is_recurring:
            resolved_dates = _resolve_dates_from_intent(intent)
            if not resolved_dates:
                 return {"success": False, "events": [], "error": "Für einen wiederkehrenden Termin konnten keine validen Daten berechnet werden."}
            for date in resolved_dates:
                events.append(Event(id=f"llm-event-{uuid.uuid4()}", name=intent.get("name") or "Unbenannte Aufgabe", type=TaskType.APPOINTMENT, duration_minutes=intent.get("duration_minutes") or 60, fixed_start_time=date, priority=intent.get("priority") or 3, preferred_time_block=intent.get("preferred_time_block")))
        else:
            planning_start_offset = 0
            today = datetime.now()
            if intent.get("time_period") == "next_week":
                start_of_next_week = today + timedelta(days=-today.weekday(), weeks=1)
                planning_start_offset = (start_of_next_week.date() - today.date()).days
                logging.info(f"Zeitraum 'nächste Woche' erkannt. Setze Planungsstart-Offset auf {planning_start_offset} Tage.")

            events.append(Event(id=f"llm-event-{uuid.uuid4()}", name=intent.get("name") or "Unbenannte Aufgabe", type=TaskType.TASK, duration_minutes=intent.get("duration_minutes") or 60, fixed_start_time=None, priority=intent.get("priority") or 3, preferred_time_block=intent.get("preferred_time_block"), planning_window_start_day=planning_start_offset))
        
        return {"success": True, "events": events, "error": None}

    except Exception as e:
        logging.error(f"Fehler bei der Gemini Analyse oder Datums-Auflösung: {e}\nRohe Antwort: {raw_json_text}")
        return {"success": False, "events": [], "error": str(e)}

async def parse_schedule_from_file(file_contents: bytes) -> List[Event]:
    model = genai.GenerativeModel('gemini-2.5-flash')
    try:
        image = Image.open(io.BytesIO(file_contents))
        system_prompt = "..." 
        response = await model.generate_content_async([system_prompt, image])
        raw_json_text = response.text.strip().replace("```json", "").replace("```", "")
        parsed_json = json.loads(raw_json_text)
        events = []
        if not isinstance(parsed_json, list): parsed_json = [parsed_json]
        for item in parsed_json:
            item['id'] = str(item.get('id', f"ocr-event-{uuid.uuid4()}"))
            events.append(Event(**item))
        logging.info(f"KI hat {len(events)} Termine aus der Datei extrahiert.")
        return events
    except Exception as e:
        logging.error(f"Fehler bei der Analyse der Stundenplan-Datei: {e}")
        return []

async def generate_schedule_explanation(schedule: List[ScheduledSlot], user_request: str = "", profile: UserProfile | None = None) -> str:
    model = genai.GenerativeModel('gemini-2.5-flash')
    schedule_str = "\n".join([f"- {s.name}: {s.start_time.strftime('%Y-%m-%d %H:%M')} - {s.end_time.strftime('%H:%M')}" for s in schedule])
    context = ""
    if profile:
        context = f"Der Nutzer ist {profile.occupation or 'nicht spezifiziert'}. Sprich ihn/sie entsprechend an."

    prompt = f"""
    Du bist ein freundlicher Planungsassistent.
    {context}
    Der Nutzer wollte hinzufügen: '{user_request}'
    Der erstellte Plan ist:
    {schedule_str}

    Fasse die wichtigsten Entscheidungen in 1-2 Sätzen zusammen.
    Erkläre kurz, warum der Plan so aussieht und gehe dabei auf den Nutzerkontext ein.
    Sei ermutigend und persönlich.
    """
    try:
        response = await model.generate_content_async(prompt)
        return response.text
    except Exception as e:
        logging.error(f"Fehler bei der Erklärungs-Generierung: {e}")
        return "Hier ist dein optimierter Plan!"

async def generate_conflict_resolution_suggestions(conflicting_events: List[Event], newly_requested_task: str, profile: UserProfile) -> List[ResolutionSuggestion]:
    model = genai.GenerativeModel('gemini-2.5-flash')
    conflict_str = "\n".join([f"- '{e.name}' am {e.fixed_start_time.strftime('%Y-%m-%d %H:%M')}" for e in conflicting_events])
    system_prompt = "..."
    try:
        response = await model.generate_content_async(system_prompt, generation_config={"response_mime_type": "application/json"})
        suggestions_data = json.loads(response.text)
        validated_suggestions = [ResolutionSuggestion(**data) for data in suggestions_data]
        return validated_suggestions
    except Exception as e:
        logging.error(f"Fehler bei der Generierung von Lösungsvorschlägen: {e}")
        return [
            ResolutionSuggestion(
                suggestion_text="Versuche, die Aufgabe manuell zu einer anderen Zeit hinzuzufügen.",
                action="show_manual_entry",
                payload={}
            )
        ]
