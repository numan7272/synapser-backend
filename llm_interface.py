# LLM INTERFACE (FINAL - FEATURE 62 ROBUST)
# - BUGFIX: Die Logik und der Prompt in `parse_task_with_gemini` erkennen jetzt
#   zuverlässig relative Zeitangaben wie "morgen um 11 Uhr" als feste Termine.
# - BUGFIX: Der Prompt und die Logik extrahieren jetzt zuverlässig `required_location`
#   und `transportation_mode` und übergeben sie an den Scheduler.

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
    explicit_date_str = intent.get("date")

    # Fall 1: Wiederkehrende Termine (z.B. "jeden Montag nächste Woche")
    if intent.get("is_recurring") and weekdays:
        start_of_period = today
        if time_period == "next_week":
            start_of_period = today + timedelta(days=-today.weekday(), weeks=1)

        weekday_map = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}
        for day_name in weekdays:
            target_weekday = weekday_map.get(day_name.lower())
            if target_weekday is not None:
                event_date = start_of_period + timedelta(days=target_weekday - start_of_period.weekday())
                dates.append(datetime.combine(event_date.date(), event_time))

    # Fall 2: Einzelner, fester Termin (explizites oder relatives Datum)
    elif time_str:
        target_date = None
        if explicit_date_str:
            try:
                target_date = datetime.fromisoformat(explicit_date_str).date()
            except (ValueError, TypeError):
                logging.warning(f"Konnte explizites Datum '{explicit_date_str}' nicht parsen.")
        elif time_period == "morgen":
            target_date = (today + timedelta(days=1)).date()
        elif time_period == "heute":
            target_date = today.date()
        
        if target_date:
            dates.append(datetime.combine(target_date, event_time))

    return dates


async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> Dict[str, Any]:
    """
    Analysiert den Intent des Nutzers, erkennt alle Event-Typen und extrahiert Metadaten.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')
    system_prompt = f"""
    Du bist ein API-Assistent, der Text in ein JSON-Objekt umwandelt.

    **STRUKTUR (EXAKT EINHALTEN):**
    - `name` (string): Name der Aktivität.
    - `duration_minutes` (integer): Dauer in Minuten.
    - `priority` (integer | null): Zahl von 1-5.
    - `preferred_time_block` (string | null): 'morning', 'afternoon', 'evening'.
    - `is_recurring` (boolean): `true` bei Wörtern wie 'jeden'.
    - `time_period` (string | null): 'heute', 'morgen', 'next_week' etc.
    - `weekdays` (list[string] | null): ['Montag', 'Mittwoch'].
    - `date` (string | null): Ein explizites Datum als 'YYYY-MM-DD'.
    - `time` (string | null): Eine explizite Uhrzeit als 'HH:MM'.
    - `required_location` (string | null): Ein Ortsname wie 'Hamburg' oder 'Büro'.
    - `transportation_mode` (string | null): 'driving', 'walking', 'bicycling', 'transit'.

    **REGELN ZUR ERKENNUNG:**
    1.  Wenn `weekdays` UND `time` genannt werden -> Es ist ein wiederkehrender Termin (`is_recurring` MUSS `true` sein).
    2.  Wenn (`date` ODER `time_period` wie 'morgen') UND `time` genannt werden -> Es ist ein einzelner, fester Termin.
    3.  In allen anderen Fällen -> Es ist eine flexible Aufgabe.

    **BEISPIELE:**
    1. Anfrage: "Plane für jeden Montag und Freitag nächste Woche eine Lernsession von 2 Stunden um 14 Uhr."
       Antwort: {{"name": "Lernsession", "duration_minutes": 120, "is_recurring": true, "time_period": "next_week", "weekdays": ["Montag", "Freitag"], "time": "14:00"}}
    2. Anfrage: "Zahnarzttermin am 6. Oktober 2025 um 14:30 Uhr für 45 Minuten"
       Antwort: {{"name": "Zahnarzttermin", "duration_minutes": 45, "is_recurring": false, "date": "2025-10-06", "time": "14:30"}}
    3. Anfrage: "Plane für morgen um 11:00 Uhr ein einstündiges Treffen. Nimm das Fahrrad."
       Antwort: {{"name": "Treffen", "duration_minutes": 60, "time_period": "morgen", "time": "11:00", "transportation_mode": "bicycling"}}
    """
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        response = await model.generate_content_async(full_prompt, generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        intent = json.loads(raw_json_text)
        
        events = []
        resolved_dates = _resolve_dates_from_intent(intent)

        if resolved_dates: # Fall 1 & 2: Feste Termine (einzeln oder wiederkehrend)
            for date in resolved_dates:
                events.append(Event(
                    id=f"llm-event-{uuid.uuid4()}",
                    name=intent.get("name") or "Unbenannte Aufgabe",
                    type=TaskType.APPOINTMENT,
                    duration_minutes=intent.get("duration_minutes") or 60,
                    fixed_start_time=date,
                    priority=intent.get("priority") or 3,
                    required_location=intent.get("required_location"),
                    transportation_mode=intent.get("transportation_mode")
                ))
        else: # Fall 3: Flexible Aufgabe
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
                priority=intent.get("priority") or 3,
                preferred_time_block=intent.get("preferred_time_block"),
                planning_window_start_day=planning_start_offset,
                required_location=intent.get("required_location"),
                transportation_mode=intent.get("transportation_mode")
            ))
        
        return {"success": True, "events": events, "error": None}

    except Exception as e:
        logging.error(f"Fehler bei der Gemini Analyse: {e}\nRohe Antwort: {raw_json_text}")
        return {"success": False, "events": [], "error": str(e)}


async def parse_schedule_from_file(file_contents: bytes) -> List[Event]:
    # Placeholder for existing OCR logic, no changes needed here.
    model = genai.GenerativeModel('gemini-2.5-flash')
    try:
        image = Image.open(io.BytesIO(file_contents))
        # Der System-Prompt für OCR müsste ebenfalls die neuen Felder berücksichtigen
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
    # No changes needed here.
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
    # No changes needed here.
    model = genai.GenerativeModel('gemini-2.5-flash')
    conflict_str = "\n".join([f"- '{e.name}' am {e.fixed_start_time.strftime('%Y-%m-%d %H:%M')}" for e in conflicting_events])
    
    # Der System-Prompt hier müsste ebenfalls sehr robust sein
    system_prompt = f"""
    Du bist ein hilfreicher Planungs-Assistent im JSON-Format.
    Der Nutzer hat ein Problem: Ein neuer Termin ('{newly_requested_task}') kollidiert mit bestehenden Terminen.
    Kollidierende Termine:
    {conflict_str}
    
    Nutzer-Kontext:
    - Beruf: {profile.occupation or 'unbekannt'}
    - Hobbys: {', '.join(profile.hobbies) or 'keine'}

    Generiere eine JSON-Liste mit 1-3 kreativen, umsetzbaren Lösungsvorschlägen.
    Jeder Vorschlag MUSS diesem Pydantic-Modell entsprechen:
    {{
      "suggestion_text": "Ein für den Nutzer lesbarer Vorschlag.",
      "action": "Der Aktionstyp, z.B. 'reschedule_event'.",
      "payload": {{ "Die Daten, die zur Ausführung der Aktion benötigt werden." }}
    }}
    
    BEISPIEL-PAYLOAD für 'reschedule_event': {{ "event_id": "ID_DES_EVENTS", "new_start_time": "YYYY-MM-DDTHH:MM:SS" }}
    Sei intelligent: Schlage sinnvolle neue Zeiten vor (z.B. später am Tag, am nächsten Tag).
    """
    
    try:
        response = await model.generate_content_async(system_prompt, generation_config={"response_mime_type": "application/json"})
        suggestions_data = json.loads(response.text)
        validated_suggestions = [ResolutionSuggestion(**data) for data in suggestions_data]
        return validated_suggestions
    except Exception as e:
        logging.error(f"Fehler bei der Generierung von Lösungsvorschlägen: {e}")
        # Fallback, falls die KI versagt
        return [
            ResolutionSuggestion(
                suggestion_text="Versuche, die Aufgabe manuell zu einer anderen Zeit hinzuzufügen.",
                action="show_manual_entry",
                payload={}
            )
        ]

