# LLM INTERFACE (VOLLSTÄNDIG - FEATURE 41)
# - Enthält jetzt alle drei KI-Funktionen: Vision, Text-Analyse und Erklärungs-Generierung.

import google.generativeai as genai
import os
from dotenv import load_dotenv
import json
from models import Event, ScheduledSlot, UserProfile, TransportationMode
from typing import List
import uuid
import logging

# Notwendig für die Bildverarbeitung
import io
from PIL import Image

# API-Schlüssel laden
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GEMINI_API_KEY)


# --- FUNKTION 1: STUNDENPLAN-IMPORT (VISION) ---
async def parse_schedule_from_file(file_contents: bytes) -> List[Event]:
    """
    Nutzt das Gemini Vision-Modell, um Termine aus einer Bild-Datei zu extrahieren.
    """
    model = genai.GenerativeModel('gemini-2.5-pro')

    try:
        image = Image.open(io.BytesIO(file_contents))

        system_prompt = f"""
        Du bist ein OCR-Spezialist. Deine Aufgabe ist es, aus dem folgenden Bild eines Stundenplans
        alle Termine zu extrahieren und sie in eine JSON-Liste von Event-Objekten umzuwandeln.
        Ignoriere leere Zellen. Konzentriere dich nur auf die Einträge mit Inhalt.

        **STRUKTUR:**
        - `id` (string): Eine eindeutige ID.
        - `name` (string): Der Name des Fachs oder der Vorlesung.
        - `type` (string): Setze dies immer auf 'fixed_appointment'.
        - `duration_minutes` (integer): Die Dauer des Termins in Minuten.
        - `fixed_start_time` (string): Die exakte Startzeit im Format 'YYYY-MM-DDTHH:MM:SS'. Nimm das Datum des kommenden Montags als Startpunkt für die Woche.
        - `priority` (integer): Setze dies immer auf 1 (höchste Priorität).
        - `required_location` (string | null): Der Raum oder Ort, falls angegeben.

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

# --- FUNKTION 2: TEXT-ANALYSE (NATÜRLICHE SPRACHE) ---
async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> List[Event]:
    """
    Analysiert einen Benutzersatz und korrigiert proaktiv mögliche Typfehler und Halluzinationen der KI.
    """
    model = genai.GenerativeModel('gemini-2.5-pro')

    context = ""
    if profile:
        context += f"Kontext über den Nutzer: Heimatort ist {profile.home_location}."
        if profile.hobbies:
            context += f" Seine/Ihre Hobbies sind: {', '.join(profile.hobbies)}."
        context += "\n"

    system_prompt = f"""
    Du bist ein API-Assistent. Deine einzige Aufgabe ist es, Text in eine JSON-Liste umzuwandeln.
    Halte dich EXAKT an die folgende Struktur. Erfinde KEINE zusätzlichen Felder.

    **STRUKTUR:**
    - `id` (string): Eine eindeutige ID.
    - `name` (string): Kurzer Name der Aktivität am Zielort.
    - `type` (string): MUSS 'flexible_task' oder 'fixed_appointment' sein.
    - `duration_minutes` (integer): Dauer in Minuten.
    - `fixed_start_time` (string | null): 'YYYY-MM-DDTHH:MM:SS' oder null.
    - `priority` (integer): Eine Zahl von 1-5.
    - `required_location` (string | null): Der Ort.
    - `is_weather_dependent` (boolean): true oder false.
    - `transportation_mode` (string | null): 'driving', 'walking', 'bicycling', oder 'transit'.

    **SEHR WICHTIGE REGELN:**
    1. Extrahiere die finale Aktivität, nicht die Reise (z.B. "Meeting" statt "Fahrt zum Meeting").
    2. Achte ZWINGEND auf Verkehrsmittel: 'Fahrrad' -> 'bicycling', 'Auto' -> 'driving', etc. Standard ist 'driving'.
    3. Wenn kein Ort genannt wird (z.B. bei "Joggen gehen"), setze `required_location` auf null.
    """
    raw_json_text = ""
    try:
        full_prompt = f"{system_prompt}\n\nBenutzereingabe: '{user_text}'"
        response = await model.generate_content_async(full_prompt, generation_config={"response_mime_type": "application/json"})
        raw_json_text = response.text
        parsed_json = json.loads(raw_json_text)
        
        events = []
        if not isinstance(parsed_json, list): parsed_json = [parsed_json]

        for item in parsed_json:
            item['id'] = str(item.get('id', f"llm-event-{uuid.uuid4()}"))
            if isinstance(item.get('priority'), str):
                prio_map = {"hoch": 1, "mittel": 3, "niedrig": 5, "high": 1, "medium": 3, "low": 5}
                item['priority'] = prio_map.get(item['priority'].lower(), 3)
            if 'type' not in item:
                item['type'] = 'fixed_appointment' if item.get('fixed_start_time') else 'flexible_task'
            if 'duration_in_minutes' in item and 'duration_minutes' not in item:
                item['duration_minutes'] = item['duration_in_minutes']
            events.append(Event(**item))
        
        return events

    except Exception as e:
        logging.error(f"Fehler bei der Gemini Analyse: {e}\nRohe Antwort: {raw_json_text}")
        return []

# --- FUNKTION 3: ERKLÄRUNGS-GENERIERUNG ---
async def generate_schedule_explanation(
    schedule: List[ScheduledSlot], 
    user_request: str = "", 
    profile: UserProfile | None = None
) -> str:
    """
    Generiert eine Erklärung und nutzt das Nutzerprofil für eine persönlichere Ansprache.
    """
    model = genai.GenerativeModel('gemini-2.5-pro')
    
    schedule_str = "\n".join([f"- {s.name}: {s.start_time.strftime('%H:%M')} - {s.end_time.strftime('%H:%M')}" for s in schedule])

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