# LLM INTERFACE (ROBUSTHEITS-UPDATE)
# - Fix: Behandelt 'null' Werte von Gemini korrekt als 0 oder False.
# - Verhindert Abstürze bei '>' Vergleichen.

import google.generativeai as genai
import os
from dotenv import load_dotenv
import json
from models import Event, ScheduledSlot, UserProfile, TransportationMode, TaskType, ResolutionSuggestion, ConflictInfo
from typing import List, Dict, Any
import uuid
import logging
from datetime import datetime, timedelta, time
import io
from PIL import Image

# API-Schlüssel laden
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GOOGLE_API_KEY)


def _resolve_dates_from_intent(intent: Dict[str, Any], is_single_event: bool) -> List[datetime]:
    """
    Berechnet Datumsangaben basierend auf dem vom LLM gelieferten JSON.
    """
    dates = []
    today = datetime.now()
    time_str = intent.get("time")
    event_time = time.fromisoformat(time_str) if time_str else time(10, 0)
    
    # Fall 1: Das LLM hat bereits ein konkretes Datum berechnet
    if intent.get("date"):
         try:
            event_date = datetime.fromisoformat(intent["date"])
            dates.append(datetime.combine(event_date.date(), event_time))
            return dates
         except (ValueError, TypeError):
            pass

    # Fall 2: Wochentage-Logik
    weekdays = intent.get("weekdays")
    
    # BUGFIX: Sicherstellen, dass weeks_ahead eine Zahl ist (0 wenn None)
    weeks_ahead = intent.get("weeks_ahead")
    if weeks_ahead is None:
        weeks_ahead = 1 if intent.get("time_period") == "next_week" else 0

    weekday_map = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}

    if weekdays:
        start_of_target_week = today + timedelta(days=-today.weekday(), weeks=weeks_ahead)
        for day_name in weekdays:
            target_weekday = weekday_map.get(day_name.lower())
            if target_weekday is not None:
                event_date = start_of_target_week + timedelta(days=target_weekday)
                if event_date.date() < today.date() and weeks_ahead == 0:
                     event_date += timedelta(days=7)
                
                dates.append(datetime.combine(event_date.date(), event_time))

    return dates


async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> Dict[str, Any]:
    """
    Analysiert den Intent des Nutzers.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')
    today_str = datetime.now().strftime("%Y-%m-%d (%A)")

    system_prompt = f"""
    Du bist ein API-Assistent, der Text in ein JSON-Objekt umwandelt.
    HEUTE IST: {today_str}
    
    Wenn der Nutzer relative Zeitangaben macht ("morgen"), BERECHNE das exakte Datum (YYYY-MM-DD) im Feld `date`.

    STRUKTUR:
    - `name` (string)
    - `duration_minutes` (integer)
    - `is_recurring` (boolean)
    - `is_flexible` (boolean)
    - `weeks_ahead` (integer | null)
    - `preferred_time_block` (string | null)
    - `time` (string | null): 'HH:MM:SS'
    - `weekdays` (list[string] | null)
    - `date` (string | null): 'YYYY-MM-DD'
    """
    
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        response = await model.generate_content_async(full_prompt, generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        
        clean_json = raw_json_text.strip().replace("```json", "").replace("```", "")
        intent = json.loads(clean_json)
        
        events = []
        is_recurring = intent.get("is_recurring", False)
        is_flexible = intent.get("is_flexible", True)

        if intent.get("date") or intent.get("time") or intent.get("weekdays"):
            is_flexible = False

        if not is_flexible:
            resolved_dates = _resolve_dates_from_intent(intent, is_single_event=not is_recurring)
            
            if not resolved_dates:
                 # Fallback: Wenn wir nichts auflösen konnten, machen wir ein generisches Event
                 # Damit der Prozess nicht abbricht, wenn der User Quatsch eingibt.
                 logging.warning(f"Konnte Datum nicht auflösen, erstelle Default-Event. Intent: {intent}")
                 events.append(Event(
                    id=f"fallback-event-{uuid.uuid4()}", 
                    name=intent.get("name") or "Unklare Aufgabe",
                    type=TaskType.TASK,
                    duration_minutes=60,
                    priority=3
                 ))
            else:
                for date in resolved_dates:
                    events.append(Event(
                        id=f"llm-event-{uuid.uuid4()}", 
                        name=intent.get("name") or "Unbenannte Aufgabe",
                        type=TaskType.APPOINTMENT,
                        duration_minutes=intent.get("duration_minutes") or 60,
                        fixed_start_time=date,
                        priority=intent.get("priority") or 3,
                        required_location=intent.get("location")
                    ))
        else:
            planning_start_offset = 0
            today = datetime.now()
            
            # --- HIER WAR DER FEHLER ---
            # Wir wandeln None sicher in 0 um
            weeks_ahead_val = intent.get("weeks_ahead")
            weeks_ahead = weeks_ahead_val if weeks_ahead_val is not None else 0
            # ---------------------------

            if weeks_ahead > 0:
                start_of_target_week = today + timedelta(days=-today.weekday(), weeks=weeks_ahead)
                planning_start_offset = (start_of_target_week.date() - today.date()).days

            events.append(Event(
                id=f"llm-event-{uuid.uuid4()}", name=intent.get("name") or "Unbenannte Aufgabe",
                type=TaskType.TASK,
                duration_minutes=intent.get("duration_minutes") or 60,
                priority=intent.get("priority") or 3,
                preferred_time_block=intent.get("preferred_time_block"),
                planning_window_start_day=planning_start_offset
            ))
        
        return {"success": True, "events": events, "error": None}

    except Exception as e:
        logging.error(f"Fehler bei der Gemini Analyse oder Datums-Auflösung: {e}\nRohe Antwort: {raw_json_text}")
        return {"success": False, "events": [], "error": str(e)}

async def parse_schedule_from_file(file_contents: bytes) -> List[Event]:
    """OCR für Stundenpläne."""
    model = genai.GenerativeModel('gemini-2.5-flash')
    try:
        image = Image.open(io.BytesIO(file_contents))
        today = datetime.now()
        next_monday = today + timedelta(days=(7 - today.weekday()))
        system_prompt = f"Extrahiere Termine. Startdatum Woche: {next_monday.strftime('%Y-%m-%d')}."
        response = await model.generate_content_async([system_prompt, image])
        raw_json_text = response.text.strip().replace("```json", "").replace("```", "")
        parsed_json = json.loads(raw_json_text)
        events = []
        if not isinstance(parsed_json, list): parsed_json = [parsed_json]
        for item in parsed_json:
            item['id'] = str(item.get('id', f"ocr-event-{uuid.uuid4()}"))
            events.append(Event(**item))
        return events
    except Exception as e:
        logging.error(f"Fehler bei der Analyse der Stundenplan-Datei: {e}")
        return []

async def generate_schedule_explanation(schedule: List[ScheduledSlot], user_request: str = "", profile: UserProfile | None = None) -> str:
    model = genai.GenerativeModel('gemini-2.5-flash')
    schedule_str = "\n".join([f"- {s.name}: {s.start_time.strftime('%Y-%m-%d %H:%M')} - {s.end_time.strftime('%H:%M')}" for s in schedule])
    prompt = f"Erkläre kurz den Plan für: '{user_request}'. Plan: {schedule_str}"
    try:
        response = await model.generate_content_async(prompt)
        return response.text
    except Exception as e:
        return "Hier ist dein Plan!"

async def generate_conflict_resolution_suggestions(conflicting_events: List[Event], newly_requested_task: str, profile: UserProfile) -> List[ResolutionSuggestion]:
    model = genai.GenerativeModel('gemini-2.5-flash')
    conflict_str = "\n".join([f"- {e.name}" for e in conflicting_events])
    system_prompt = f"Konflikt bei '{newly_requested_task}' mit: {conflict_str}. Gib 2 Lösungsvorschläge als JSON."
    try:
        response = await model.generate_content_async(system_prompt, generation_config={"response_mime_type": "application/json"})
        suggestions_data = json.loads(response.text)
        return [ResolutionSuggestion(**data) for data in suggestions_data]
    except Exception as e:
        return [ResolutionSuggestion(suggestion_text="Manuelle Anpassung nötig.", action="show_manual_entry", payload={})]