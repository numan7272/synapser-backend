# LLM INTERFACE - UPDATE FÜR WETTER-LOGIK
# Der System-Prompt wurde erweitert, damit die KI das neue Feld 'is_weather_dependent' versteht.

import google.generativeai as genai
import os
from dotenv import load_dotenv
import json
from models import Event, ScheduledSlot
from typing import List
import uuid

# Lade den API-Schlüssel sicher aus der .env Datei
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GEMINI_API_KEY)


async def parse_task_with_gemini(user_text: str) -> List[Event]:
    """
    Analysiert einen komplexen Benutzersatz, extrahiert EINE ODER MEHRERE Aufgaben
    und gibt eine Liste von Event-Objekten zurück.
    """
    model = genai.GenerativeModel('gemini-2.5-pro')

    system_prompt = """
    Du bist ein hochpräziser Assistent, der Benutzereingaben in eine JSON-Liste von Event-Objekten umwandelt.
    Deine Antwort MUSS eine valide JSON-Liste sein.
    Jedes Objekt muss exakt dem Pydantic-Modell 'Event' entsprechen.
    - 'id': Erfinde eine eindeutige ID im Format 'llm-event-<uuid>'.
    - 'name': Ein kurzer, prägnanter Name.
    - 'type': 'flexible_task' oder 'fixed_appointment'.
    - 'duration_minutes': Eine Zahl.
    - 'fixed_start_time': String im Format 'YYYY-MM-DDTHH:MM:SS' oder null. Verwende das morgige Datum.
    - 'priority': Eine Zahl zwischen 1 und 5.
    - 'preferred_time_block': 'morning', 'afternoon', 'evening' oder null.
    - 'required_location': Ein String oder null.
    - 'is_weather_dependent': Setze dies auf true, wenn der Text Wörter wie 'draußen', 'im Park', 'wetterabhängig', 'joggen' etc. enthält. Sonst false.
    """
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        
        response = await model.generate_content_async(
            full_prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        
        raw_json_text = response.text
        parsed_json = json.loads(raw_json_text)
        
        events = []
        if not isinstance(parsed_json, list):
            parsed_json = [parsed_json]

        for item in parsed_json:
            if 'id' not in item or not item['id']:
                item['id'] = f"llm-event-{uuid.uuid4()}"
            events.append(Event(**item))
        
        print(f"INFO: KI hat {len(events)} Events erfolgreich geparst.")
        return events

    except Exception as e:
        print(f"--- FEHLER BEI DER GEMINI ANALYSE ---")
        print(f"Fehler: {e}")
        print(f"--- ROHE ANTWORT DER KI, DIE DEN FEHLER VERURSACHT HAT ---")
        print(raw_json_text)
        print("---------------------------------------------------------")
        return []


async def generate_schedule_explanation(schedule: List[ScheduledSlot], user_request: str = "") -> str:
    """
    Generiert eine freundliche, menschliche Erklärung für einen fertigen Zeitplan.
    """
    model = genai.GenerativeModel('gemini-2.5-pro')
    
    schedule_str = ""
    for slot in schedule:
        start = slot.start_time.strftime('%H:%M')
        end = slot.end_time.strftime('%H:%M')
        schedule_str += f"- {slot.name}: {start} - {end}\n"

    prompt = f"""
    Du bist ein freundlicher und hilfsbereiter Planungsassistent.
    Der Benutzer wollte folgende Aufgabe(n) hinzufügen: '{user_request}'
    Basierend darauf wurde folgender optimierter Tagesplan erstellt:
    {schedule_str}

    Fasse die wichtigsten Entscheidungen in 1-2 Sätzen zusammen.
    Erkläre kurz, warum die Aufgaben so angeordnet wurden.
    Wenn der Plan leer ist, weil eine wetterabhängige Aufgabe wegen schlechten Wetters nicht geplant wurde, erwähne das explizit.
    Sei ermutigend und freundlich.
    """
    
    try:
        response = await model.generate_content_async(prompt)
        return response.text
    except Exception as e:
        print(f"--- FEHLER BEI DER ERKLÄRUNGS-GENERIERUNG ---")
        print(f"Fehler: {e}")
        return "Hier ist dein optimierter Plan!"

