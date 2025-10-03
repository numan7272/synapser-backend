# LLM INTERFACE (FEATURE - NUMERISCHE ZEIT-INTELLIGENZ)
# - KI-Prompt wurde erweitert, um eine variable Anzahl von Wochen zu erkennen (`weeks_ahead`).
# - Die Python-Logik (`_resolve_dates_from_intent`) berechnet das Zieldatum jetzt
#   mathematisch exakt basierend auf dem `weeks_ahead`-Wert.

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
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GOOGLE_API_KEY)


def _resolve_dates_from_intent(intent: Dict[str, Any], is_single_event: bool) -> List[datetime]:
    """
    Berechnet Datumsangaben und berücksichtigt jetzt eine variable Anzahl an Wochen in der Zukunft.
    """
    dates = []
    today = datetime.now()
    time_str = intent.get("time")
    event_time = time.fromisoformat(time_str) if time_str else time(10, 0)
    weekdays = intent.get("weekdays")
    
    # NEU: Lese den 'weeks_ahead' Wert, mit Fallbacks
    weeks_ahead = intent.get("weeks_ahead")
    if weeks_ahead is None:
        weeks_ahead = 1 if intent.get("time_period") == "next_week" else 0

    weekday_map = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}

    if weekdays:
        # Finde den Start der Zielwoche (z.B. der Montag in 3 Wochen)
        start_of_target_week = today + timedelta(days=-today.weekday(), weeks=weeks_ahead)
        
        for day_name in weekdays:
            target_weekday = weekday_map.get(day_name.lower())
            if target_weekday is not None:
                event_date = start_of_target_week + timedelta(days=target_weekday)
                dates.append(datetime.combine(event_date.date(), event_time))

    elif intent.get("date"):
         try:
            event_date = datetime.fromisoformat(intent["date"])
            dates.append(datetime.combine(event_date.date(), event_time))
         except (ValueError, TypeError):
            pass

    return dates


async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> Dict[str, Any]:
    """
    Analysiert den Intent des Nutzers mit semantischem und numerischem Zeitverständnis.
    """
    model = genai.GenerativeModel('gemini-2.5-flash')

    system_prompt = f"""
    Du bist ein API-Assistent, der Text in ein JSON-Objekt umwandelt.

    **STRUKTUR (EXAKT EINHALTEN):**
    - `name` (string): Name der Aktivität.
    - `duration_minutes` (integer): Dauer in Minuten.
    - `is_recurring` (boolean): `true` bei 'jeden', 'wöchentlich'. Sonst `false`.
    - `is_flexible` (boolean): `true` bei "Finde Zeit...". `false` bei spezifischem Zeitpunkt.
    - `weeks_ahead` (integer | null): Die Anzahl der Wochen in der Zukunft (z.B. "in 3 Wochen" -> 3). Bei "nächste Woche" -> 1. Sonst `null`.
    - `preferred_time_block` (string | null): 'morning', 'afternoon', 'evening'.
    - `time` (string | null): Genaue Uhrzeit als 'HH:MM:SS'.
    - `weekdays` (list[string] | null): Liste der Wochentage.
    - `date` (string | null): Ein explizites Datum als 'YYYY-MM-DD'.

    **BEISPIELE:**
    1. Anfrage: "Plane für den Montag in drei Wochen ein Meeting."
       Antwort: {{ "name": "Meeting", "is_recurring": false, "is_flexible": false, "weeks_ahead": 3, "weekdays": ["Montag"] }}
    2. Anfrage: "Nächsten Montag eine Lernsession."
       Antwort: {{ "name": "Lernsession", "is_recurring": false, "is_flexible": false, "weeks_ahead": 1, "weekdays": ["Montag"] }}
    3. Anfrage: "FINDE NÄCHSTE WOCHE Zeit für eine Lernsession."
       Antwort: {{ "name": "Lernsession", "is_recurring": false, "is_flexible": true, "weeks_ahead": 1 }}
    """
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        response = await model.generate_content_async(full_prompt, generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        intent = json.loads(raw_json_text)
        events = []

        is_recurring = intent.get("is_recurring", False)
        is_flexible = intent.get("is_flexible", True)

        if not is_flexible:
            resolved_dates = _resolve_dates_from_intent(intent, is_single_event=not is_recurring)
            if not resolved_dates:
                 return {"success": False, "events": [], "error": "Für einen festen Termin konnten keine validen Daten berechnet werden."}
            for date in resolved_dates:
                events.append(Event(
                    id=f"llm-event-{uuid.uuid4()}", name=intent.get("name") or "Unbenannte Aufgabe",
                    type=TaskType.APPOINTMENT,
                    duration_minutes=intent.get("duration_minutes") or 60,
                    fixed_start_time=date,
                    priority=intent.get("priority") or 3
                ))
        else:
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
    # Placeholder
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
    """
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

