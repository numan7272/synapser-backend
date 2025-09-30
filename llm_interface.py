# LLM INTERFACE (ANTI-HALLUZINATION V2)
# - Extrem verschärfter System-Prompt, um Halluzinationen zu verhindern.
# - Proaktive "Reparatur"-Logik, die häufige KI-Fehler (falsche Feldnamen, Datentypen) automatisch korrigiert.

import google.generativeai as genai
import os
from dotenv import load_dotenv
import json
from models import Event, ScheduledSlot, UserProfile, TransportationMode
from typing import List
import uuid

# Lade den API-Schlüssel...
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY nicht gefunden. Bitte in .env Datei setzen.")
genai.configure(api_key=GEMINI_API_KEY)


async def parse_task_with_gemini(user_text: str, profile: UserProfile | None = None) -> List[Event]:
    """
    Analysiert einen Benutzersatz und korrigiert proaktiv mögliche Typfehler und Halluzinationen der KI.
    """
    model = genai.GenerativeModel('gemini-2.5-pro')

    context = ""
    if profile:
        context += f"Kontext über den Nutzer: Heimatort ist {profile.home_location}."
        # ... (weiterer Kontext)
        context += "\n"

    system_prompt = f"""
    Du bist ein API-Assistent. Deine einzige Aufgabe ist es, Text in eine JSON-Liste umzuwandeln.
    Halte dich EXAKT an die folgende Struktur und die Datentypen. Erfinde KEINE zusätzlichen Felder.

    **STRUKTUR:**
    - `id` (string): Eine eindeutige ID.
    - `name` (string): Kurzer Name der **Aktivität am Zielort** (z.B. "Besuch im Café", nicht "Fahrt zum Café").
    - `type` (string): MUSS 'flexible_task' oder 'fixed_appointment' sein.
    - `duration_minutes` (integer): Dauer in Minuten.
    - `fixed_start_time` (string | null): 'YYYY-MM-DDTHH:MM:SS' oder null.
    - `priority` (integer): Eine Zahl von 1-5. 'hoch' ist 1, 'mittel' ist 3, 'niedrig' ist 5.
    - `required_location` (string | null): Der Ort.
    - `is_weather_dependent` (boolean): true oder false.
    - `transportation_mode` (string | null): 'driving', 'walking', 'bicycling', oder 'transit'.

    **SEHR WICHTIGE REGELN:**
    1. **Fokus auf Aktivität:** Extrahiere die finale Aktivität, nicht die Reise. Wenn der Nutzer "Ich fahre zum Meeting" sagt, ist der `name` des Events "Meeting".
    2. **Verkehrsmittel erkennen:** Achte ZWINGEND auf Schlüsselwörter für Verkehrsmittel:
       - 'Auto', 'fahren': 'driving'
       - 'zu Fuß', 'laufen', 'gehen': 'walking'
       - 'Fahrrad', 'radeln': 'bicycling'
       - 'Bus', 'Bahn', 'Öffis': 'transit'
       Wenn ein Ort angegeben ist, aber kein Verkehrsmittel, nutze 'driving' als Standard.
    3. **Keine Orte erfinden:** Wenn kein Ort genannt wird (z.B. bei "Joggen gehen"), setze `required_location` auf null.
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
        if not isinstance(parsed_json, list): parsed_json = [parsed_json]

        for item in parsed_json:
            # --- NEU: Proaktive Reparatur-Logik ---
            
            # 1. ID-Korrektur
            item['id'] = str(item.get('id', f"llm-event-{uuid.uuid4()}"))

            # 2. Priorität von Text zu Zahl umwandeln
            if isinstance(item.get('priority'), str):
                prio_map = {"hoch": 1, "mittel": 3, "niedrig": 5, "high": 1, "medium": 3, "low": 5}
                item['priority'] = prio_map.get(item['priority'].lower(), 3)
            
            # 3. Fehlende, aber zwingend erforderliche Felder ergänzen
            if 'type' not in item:
                item['type'] = 'fixed_appointment' if item.get('fixed_start_time') else 'flexible_task'
            
            # 4. Alternative Feldnamen korrigieren
            if 'duration_in_minutes' in item and 'duration_minutes' not in item:
                item['duration_minutes'] = item['duration_in_minutes']

            events.append(Event(**item))
        
        return events

    except Exception as e:
        print(f"--- FEHLER BEI DER GEMINI ANALYSE ---")
        print(f"Fehler: {e}\nRohe Antwort: {raw_json_text}")
        return []

# Die Funktion generate_schedule_explanation bleibt unverändert.
async def generate_schedule_explanation(
    schedule: List[ScheduledSlot], 
    user_request: str = "", 
    profile: UserProfile | None = None
) -> str:
    # ... (bestehender Code)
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
        print(f"--- FEHLER BEI DER ERKLÄRUNGS-GENERIERUNG ---: {e}")
        return "Hier ist dein optimierter Plan!"

