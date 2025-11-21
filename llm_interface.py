# LLM INTERFACE (FIX: DATUMSKONTEXT)
# - Injiziert das HEUTIGE Datum in den Prompt.
# - Zwingt Gemini, relative Angaben ("morgen") direkt in YYYY-MM-DD umzurechnen.
# - Robusteres JSON-Parsing (entfernt Markdown-Ticks).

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
    
    # Fall 1: Das LLM hat bereits ein konkretes Datum berechnet (Bevorzugt)
    if intent.get("date"):
         try:
            event_date = datetime.fromisoformat(intent["date"])
            dates.append(datetime.combine(event_date.date(), event_time))
            return dates
         except (ValueError, TypeError):
            pass

    # Fall 2: Wochentage-Logik (Fallback)
    weekdays = intent.get("weekdays")
    weeks_ahead = intent.get("weeks_ahead")
    if weeks_ahead is None:
        weeks_ahead = 1 if intent.get("time_period") == "next_week" else 0

    weekday_map = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}

    if weekdays:
        start_of_target_week = today + timedelta(days=-today.weekday(), weeks=weeks_ahead)
        for day_name in weekdays:
            target_weekday = weekday_map.get(day_name.lower())
            if target_weekday is not None:
                # Wenn das Ziel in der Vergangenheit der aktuellen Woche liegt, schiebe es auf nächste Woche
                # (außer weeks_ahead ist explizit gesetzt)
                event_date = start_of_target_week + timedelta(days=target_weekday)
                if event_date.date() < today.date() and weeks_ahead == 0:
                     event_date += timedelta(days=7)
                
                dates.append(datetime.combine(event_date.date(), event_time))

    return dates


async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> Dict[str, Any]:
    """
    Analysiert den Intent des Nutzers. Injiziert das heutige Datum für korrekte Relativ-Berechnung.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')
    
    # WICHTIG: Das heutige Datum für den Kontext
    today_str = datetime.now().strftime("%Y-%m-%d (%A)")

    system_prompt = f"""
    Du bist ein API-Assistent, der Text in ein JSON-Objekt umwandelt.
    
    **WICHTIGER KONTEXT:**
    HEUTE IST: {today_str}
    
    **DEINE AUFGABE:**
    Wenn der Nutzer relative Zeitangaben macht (z.B. "morgen", "übermorgen", "nächsten Freitag"), 
    BERECHNE das exakte Datum basierend auf dem heutigen Tag und gib es im Feld `date` zurück.

    **STRUKTUR (EXAKT EINHALTEN):**
    - `name` (string): Name der Aktivität.
    - `duration_minutes` (integer): Dauer in Minuten.
    - `is_recurring` (boolean): `true` bei 'jeden', 'wöchentlich'. Sonst `false`.
    - `is_flexible` (boolean): `true` bei "Finde Zeit...". `false` bei spezifischem Zeitpunkt.
    - `weeks_ahead` (integer | null): Nur relevant für flexible Wochenplanung.
    - `preferred_time_block` (string | null): 'morning', 'afternoon', 'evening'.
    - `time` (string | null): Genaue Uhrzeit als 'HH:MM:SS'.
    - `weekdays` (list[string] | null): Liste der Wochentage.
    - `date` (string | null): Das BERECHNETE Datum als 'YYYY-MM-DD'. (Zwingend erforderlich bei "morgen" etc.)

    **BEISPIELE:**
    (Angenommen heute ist 2023-10-20, Freitag)
    1. Anfrage: "Plane für morgen ein Meeting um 10."
       Antwort: {{ "name": "Meeting", "is_recurring": false, "is_flexible": false, "date": "2023-10-21", "time": "10:00:00" }}
    """
    
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        response = await model.generate_content_async(full_prompt, generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        
        # Cleanup Markdown falls vorhanden
        clean_json = raw_json_text.strip().replace("```json", "").replace("```", "")
        intent = json.loads(clean_json)
        
        events = []
        is_recurring = intent.get("is_recurring", False)
        is_flexible = intent.get("is_flexible", True)

        # Korrektur: Wenn ein explizites Datum oder Zeit genannt wurde, ist es NICHT flexibel
        if intent.get("date") or intent.get("time") or intent.get("weekdays"):
            is_flexible = False

        if not is_flexible:
            resolved_dates = _resolve_dates_from_intent(intent, is_single_event=not is_recurring)
            
            if not resolved_dates:
                 logging.error(f"Konnte Datum nicht auflösen. Intent: {intent}")
                 return {"success": False, "events": [], "error": "Für einen festen Termin konnten keine validen Daten berechnet werden."}
            
            for date in resolved_dates:
                events.append(Event(
                    id=f"llm-event-{uuid.uuid4()}", 
                    name=intent.get("name") or "Unbenannte Aufgabe",
                    type=TaskType.APPOINTMENT,
                    duration_minutes=intent.get("duration_minutes") or 60,
                    fixed_start_time=date,
                    priority=intent.get("priority") or 3,
                    required_location=intent.get("location") # Falls das LLM Location extrahiert
                ))
        else:
            # Flexible Logik bleibt gleich
            planning_start_offset = 0
            today = datetime.now()
            weeks_ahead = intent.get("weeks_ahead", 0)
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
    """
    Nutzt das Gemini Vision-Modell, um Termine aus einer Bild-Datei zu extrahieren.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')

    try:
        image = Image.open(io.BytesIO(file_contents))
        today = datetime.now()
        next_monday = today + timedelta(days=(7 - today.weekday()))

        system_prompt = f"""
        Du bist ein OCR-Spezialist. Extrahiere Termine aus dem Stundenplan-Bild.
        Kontext: Die Woche des Stundenplans beginnt am kommenden Montag, dem {next_monday.strftime('%Y-%m-%d')}.

        **STRUKTUR (JSON Liste):**
        - `name` (string)
        - `type`: 'fixed_appointment'
        - `duration_minutes` (integer)
        - `fixed_start_time` (string 'YYYY-MM-DDTHH:MM:SS') - Nutze das Datum der kommenden Woche.
        - `priority`: 1
        - `required_location` (string | null)

        Gib NUR die JSON-Liste zurück.
        """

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
    if profile and profile.occupation:
        context = f"Der Nutzer ist von Beruf {profile.occupation}."

    prompt = f"""
    Du bist Synapser, ein persönlicher Assistent.
    {context}
    Anfrage: '{user_request}'
    Plan:
    {schedule_str}

    Erkläre kurz (2 Sätze), wie du geplant hast. Erwähne Wetter oder Fahrzeiten, falls relevant.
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
    Konfliktlöser.
    Anfrage: '{newly_requested_task}'
    Konflikt mit:
    {conflict_str}

    Generiere JSON-Liste (ResolutionSuggestion) mit 2 Lösungsvorschlägen.
    """
    try:
        response = await model.generate_content_async(system_prompt, generation_config={"response_mime_type": "application/json"})
        suggestions_data = json.loads(response.text)
        validated_suggestions = [ResolutionSuggestion(**data) for data in suggestions_data]
        return validated_suggestions
    except Exception as e:
        return [ResolutionSuggestion(suggestion_text="Manuelle Anpassung nötig.", action="show_manual_entry", payload={})]