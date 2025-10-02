# LLM INTERFACE (FINAL - Bugfix Single Fixed Events)
# - Der System-Prompt und die Logik in `parse_task_with_gemini` wurden überarbeitet,
#   um einzelne, feste Termine (z.B. "Zahnarzt am 6.10. um 14:30") korrekt
#   als TaskType.APPOINTMENT zu klassifizieren.

import google.generativeai as genai
import os
import logging
from dotenv import load_dotenv
import json
from models import Event, ScheduledSlot, UserProfile, ResolutionSuggestion, TaskType
from typing import List, Dict, Any
import uuid
from datetime import datetime, timedelta, time

# Importiert für die Bildverarbeitung
import io
from PIL import Image

# --- Konfiguration ---
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GEMINI_API_KEY)

# --- Logging ---
logger = logging.getLogger(__name__)


def _resolve_dates_from_intent(intent: Dict[str, Any]) -> List[datetime]:
    """
    Berechnet die exakten Datumsangaben für wiederkehrende oder explizit datierte Aufgaben.
    """
    dates = []
    today = datetime.now()
    time_str = intent.get("time")
    event_time = time.fromisoformat(time_str) if time_str else time(9, 0) # Fallback, sollte aber durch Prompt abgedeckt sein
    
    # Fall 1: Wiederkehrender Termin (z.B. nächste Woche montags)
    if intent.get("is_recurring") and intent.get("weekdays"):
        time_period = intent.get("time_period")
        if time_period == "next_week":
            start_of_next_week = today + timedelta(days=-today.weekday(), weeks=1)
            weekday_map = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}
            for day_name in intent.get("weekdays", []):
                target_weekday = weekday_map.get(day_name.lower())
                if target_weekday is not None:
                    event_date = start_of_next_week + timedelta(days=target_weekday)
                    dates.append(datetime.combine(event_date.date(), event_time))
    
    # Fall 2: Einzelner, fester Termin (z.B. am 6. Oktober)
    elif not intent.get("is_recurring") and intent.get("date"):
        try:
            event_date = datetime.fromisoformat(intent["date"])
            dates.append(datetime.combine(event_date.date(), event_time))
        except (ValueError, TypeError):
            logger.warning(f"Konnte Datum {intent.get('date')} nicht verarbeiten.")
            pass

    return dates


async def parse_task_with_gemini(user_text: str, profile: UserProfile) -> Dict[str, Any]:
    """
    Analysiert den Intent des Nutzers, verarbeitet wiederkehrende, einzelne feste
    und flexible Aufgaben und gibt eine Liste von Event-Objekten zurück.
    """
    model = genai.GenerativeModel("gemini-2.5-flash")
    
    # BUGFIX: Der System-Prompt wurde überarbeitet, um alle drei Event-Typen zu erkennen.
    system_prompt = f"""
    You are a high-precision assistant that converts user input into a single JSON object representing the user's intent.
    Your response MUST be a valid JSON object.
    
    **CRITICAL RULES FOR CLASSIFICATION:**
    1.  **Fixed Recurring Event:** If the user specifies weekdays (e.g., 'every Monday') AND an exact time (e.g., 'at 10 am'), you MUST set `is_recurring` to `true`.
    2.  **Single Fixed Event:** If the user specifies an exact date (e.g., 'on October 6th') AND an exact time, you MUST set `is_recurring` to `false` but extract the `date` and `time`.
    3.  **Flexible Task:** Only if NO exact time is mentioned (e.g., "sometime next week", "in the morning"), it is a flexible task. Set `is_recurring` to `false` and `date`/`time` to `null`.

    STRUCTURE (STICK TO THIS EXACTLY):
    - `name` (string): Name of the activity.
    - `duration_minutes` (integer): Duration in minutes.
    - `is_recurring` (boolean): See CRITICAL RULES.
    - `time` (string | null): 'HH:MM:SS'. Required for fixed events.
    - `date` (string | null): 'YYYY-MM-DD'. Required for single fixed events.
    - `weekdays` (list[string] | null): List of weekdays (in German). Required for recurring events.
    - `time_period` (string | null): 'next_week', etc.
    - `priority` (integer | null): Number from 1-5.
    - `preferred_time_block` (string | null): 'morning', 'afternoon', 'evening'.
    - `required_location` (string | null): A location if mentioned.
    - `is_weather_dependent` (boolean): `true` for outdoor activities.
    - `transportation_mode` (string | null): 'driving', 'walking', 'bicycling', 'transit'.

    **EXAMPLES:**
    1. User Input: "Plane für jeden Montag und Mittwoch nächste Woche eine Lernsession von 2 Stunden, jeweils um 10 Uhr."
       Your Response: {{ "name": "Lernsession", "duration_minutes": 120, "is_recurring": true, "time_period": "next_week", "weekdays": ["Montag", "Mittwoch"], "time": "10:00:00", "date": null }}
    2. User Input: "Zahnarzttermin am 6. Oktober 2025 um 14:30 Uhr für 45 Minuten"
       Your Response: {{ "name": "Zahnarzttermin", "duration_minutes": 45, "is_recurring": false, "date": "2025-10-06", "time": "14:30:00", "weekdays": null }}
    3. User Input: "Finde nächste Woche 4 Stunden Zeit für die Quartalszahlen, am besten am Vormittag."
       Your Response: {{ "name": "Quartalszahlen vorbereiten", "duration_minutes": 240, "is_recurring": false, "preferred_time_block": "morning", "time_period": "next_week", "date": null, "time": null }}

    USER PROFILE FOR CONTEXT:
    - Occupation: {profile.occupation}
    - Hobbies: {", ".join(profile.hobbies)}
    """
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nUser input: '{user_text}'"
        response = await model.generate_content_async(
            full_prompt, generation_config={"response_mime_type": "application/json"}
        )
        raw_json_text = response.text
        intent = json.loads(raw_json_text)
        
        events = []
        
        # Logik-Update: Unterscheide klar zwischen festen und flexiblen Terminen
        is_fixed_event = intent.get("time") is not None and (intent.get("date") is not None or intent.get("weekdays") is not None)

        if is_fixed_event:
            resolved_dates = _resolve_dates_from_intent(intent)
            if not resolved_dates:
                return {"success": False, "events": [], "error": "Für einen festen Termin konnten keine validen Daten berechnet werden."}
            for date_val in resolved_dates:
                events.append(Event(
                    id=f"llm-event-{uuid.uuid4()}",
                    name=intent.get("name") or "Fester Termin",
                    type=TaskType.APPOINTMENT, # Wichtig: Immer als fester Termin behandeln
                    duration_minutes=intent.get("duration_minutes") or 60,
                    fixed_start_time=date_val,
                    priority=intent.get("priority") or 3
                ))
        else: # Es ist eine flexible Aufgabe
            planning_start_offset = 0
            today = datetime.now()
            if intent.get("time_period") == "next_week":
                start_of_next_week = today + timedelta(days=-today.weekday(), weeks=1)
                planning_start_offset = (start_of_next_week.date() - today.date()).days
            
            events.append(Event(
                id=f"llm-event-{uuid.uuid4()}",
                name=intent.get("name") or "Flexible Aufgabe",
                type=TaskType.TASK,
                duration_minutes=intent.get("duration_minutes") or 60,
                priority=intent.get("priority") or 3,
                preferred_time_block=intent.get("preferred_time_block"),
                planning_window_start_day=planning_start_offset
                # ... weitere flexible Attribute hier ...
            ))
        
        logger.info(f"KI hat {len(events)} Events erfolgreich aus '{user_text}' geparst. Typ: {'Fixed' if is_fixed_event else 'Flexible'}")
        return {"success": True, "events": events}

    except Exception as e:
        logger.error(f"Fehler bei der Gemini-Analyse für Text: '{user_text}'. Fehler: {e}", exc_info=True)
        logger.error(f"Rohe KI-Antwort, die den Fehler verursacht hat: {raw_json_text}")
        return {"success": False, "error": "Die KI konnte die Aufgabe nicht verarbeiten.", "raw": raw_json_text}

# ... (Rest der Datei bleibt unverändert) ...

async def parse_schedule_from_file(file_contents: bytes) -> List[Event]:
    model = genai.GenerativeModel('gemini-2.5-flash')
    try:
        image = Image.open(io.BytesIO(file_contents))
        system_prompt = """
        You are an OCR assistant. Analyze the image of a schedule and convert it into a JSON list of Event objects.
        Each object must have 'name', 'type' ('fixed_appointment'), 'duration_minutes', and 'fixed_start_time'.
        Infer dates and times as best as you can. Your entire output must be only the JSON list.
        """
        response = await model.generate_content_async([system_prompt, image], generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        parsed_json = json.loads(raw_json_text)
        
        events = []
        if not isinstance(parsed_json, list): parsed_json = [parsed_json]
        for item in parsed_json:
            item['id'] = str(item.get('id', f"ocr-event-{uuid.uuid4()}"))
            events.append(Event(**item))
            
        logging.info(f"KI hat {len(events)} Termine aus der hochgeladenen Datei extrahiert.")
        return events
    except Exception as e:
        logging.error(f"Fehler bei der Analyse der Stundenplan-Datei: {e}", exc_info=True)
        return []


async def generate_schedule_explanation(schedule: List[ScheduledSlot], user_request: str, profile: UserProfile) -> str:
    model = genai.GenerativeModel("gemini-2.5-flash")
    schedule_str = "\n".join([f"- {slot.name}: {slot.start_time.strftime('%Y-%m-%d %H:%M')} - {slot.end_time.strftime('%H:%M')}" for slot in schedule])

    prompt = f"""
    You are a friendly and helpful planning assistant named Synapser.
    The user, whose profession is {profile.occupation}, wanted to add the following task(s): '{user_request}'
    
    Based on this, the following optimized schedule was created:
    {schedule_str}

    Summarize the key decisions in 1-2 friendly sentences.
    Briefly explain why the tasks were arranged this way.
    If the schedule is empty because a weather-dependent task was skipped, mention this explicitly.
    Be encouraging and address the user in a positive tone. Your response must be in German.
    """
    try:
        response = await model.generate_content_async(prompt)
        return response.text
    except Exception as e:
        logger.error(f"Fehler bei der Erklärungs-Generierung: {e}", exc_info=True)
        return "Hier ist dein optimierter Plan!"


async def generate_conflict_resolution_suggestions(conflicting_events: List[Event], newly_requested_task: str, profile: UserProfile) -> List[ResolutionSuggestion]:
    model = genai.GenerativeModel("gemini-2.5-flash")
    
    conflict_str = ""
    for event in conflicting_events:
        time_str = event.fixed_start_time.strftime('%Y-%m-%d %H:%M') if event.fixed_start_time else "flexibel"
        conflict_str += f"- ID: {event.id}, Name: {event.name}, Zeit: {time_str}, Priorität: {event.priority}\n"

    system_prompt = f"""
    You are an expert problem solver. A user has a scheduling conflict. Your task is to provide smart, actionable suggestions as a JSON list.
    Each suggestion must be an object with three fields: 'suggestion_text' (user-readable, in German), 'action' (a machine-readable string), and 'payload' (a JSON object).
    The only supported action for now is 'reschedule_event'.

    CONTEXT:
    - User Profile: Occupation is {profile.occupation}, Hobbies are {", ".join(profile.hobbies)}.
    - The user tried to add: "{newly_requested_task}"
    - This conflicts with these existing fixed events:
    {conflict_str}

    RULES:
    1. Your entire output MUST be a valid JSON list of suggestion objects. Do not add any text before or after the list.
    2. For 'reschedule_event', the payload MUST contain 'event_id' and 'new_start_time' (as a 'YYYY-MM-DDTHH:MM:SS' string).
    3. Generate 1-3 creative and logical suggestions. For example, suggest moving a conflicting event to a later time on the same day.
    4. The suggestions must be in German.

    EXAMPLE of a valid response:
    [
      {{
        "suggestion_text": "Verschiebe den 'Zahnarzttermin' auf 16:00 Uhr, um Platz zu schaffen.",
        "action": "reschedule_event",
        "payload": {{
          "event_id": "fix-1",
          "new_start_time": "2025-10-04T16:00:00"
        }}
      }}
    ]
    """
    try:
        response = await model.generate_content_async(
            system_prompt, generation_config={"response_mime_type": "application/json"}
        )
        suggestions_json = json.loads(response.text)
        
        suggestions = [ResolutionSuggestion(**s) for s in suggestions_json]
        logger.info(f"{len(suggestions)} Lösungsvorschläge für Konflikt erfolgreich generiert.")
        return suggestions
    except Exception as e:
        logger.error(f"Fehler bei der Generierung von Konfliktlösungen: {e}", exc_info=True)
        return []

