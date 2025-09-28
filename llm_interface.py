import os
import json
from datetime import datetime, date, timedelta
from models import Event, TaskType, TimePreference
import google.generativeai as genai
from dotenv import load_dotenv
from pydantic import ValidationError

# --- SICHERE API-SCHLÜSSEL KONFIGURATION ---
load_dotenv()

try:
    API_KEY = os.environ.get("GEMINI_API_KEY")
    if not API_KEY or API_KEY == "DEIN_API_SCHLUESSEL_HIER":
        print("WARNUNG: Der GEMINI_API_KEY wurde nicht in der .env-Datei gefunden oder noch nicht ersetzt.")
    else:
        genai.configure(api_key=API_KEY)
except Exception as e:
    print(f"Fehler bei der Konfiguration der Gemini-API: {e}")

def get_event_schema_prompt() -> str:
    """Erstellt den Schema-Teil des Prompts für das LLM."""
    schema = Event.model_json_schema()
    if 'title' in schema:
        del schema['title']
    for prop in schema.get('properties', {}).values():
        if 'title' in prop:
            del prop['title']
    return json.dumps(schema, indent=2)

def parse_task_with_gemini(task_text: str, reference_date: date) -> Event | None:
    """
    Analysiert einen Text mit Gemini und versucht, ihn in ein Event-Objekt umzuwandeln.
    """
    if not API_KEY or API_KEY == "DEIN_API_SCHLUESSEL_HIER":
        print("GEMINI_API_KEY nicht gefunden/gesetzt. LLM-Interface kann nicht verwendet werden.")
        return None
        
    # Auf Wunsch auf das spezifische Modell 'gemini-2.5-pro' geändert.
    model = genai.GenerativeModel('gemini-2.5-pro')
    event_schema = get_event_schema_prompt()
    
    tomorrow = reference_date + timedelta(days=1)

    system_prompt = f"""
Du bist eine API zur Aufgaben-Analyse. Deine einzige Aufgabe ist es, einen Benutzer-Text in ein JSON-Objekt umzuwandeln, das exakt dem folgenden JSON-Schema entspricht.
Gib NUR das JSON-Objekt zurück, ohne umschließende Zeichen oder Erklärungen.

**HEUTIGES DATUM FÜR KONTEXT:** {reference_date.strftime('%Y-%m-%d')}
**MORGIGES DATUM FÜR KONTEXT:** {tomorrow.strftime('%Y-%m-%d')}

**Regeln für die Umwandlung:**
1.  **id**: Generiere eine temporäre ID, z.B. "llm-event-placeholder".
2.  **name**: Fasse die Aufgabe kurz und prägnant zusammen. Dieses Feld ist PFLICHT.
3.  **type**: Wenn eine exakte Uhrzeit genannt wird (z.B. "um 15 Uhr", "um 10:30"), setze den Typ auf `fixed_appointment`. Ansonsten immer auf `flexible_task`. Erlaubte Werte: "flexible_task", "fixed_appointment".
4.  **fixed_start_time**: Fülle dieses Feld NUR, wenn der Typ `fixed_appointment` ist. Ansonsten MUSS es `null` sein. Verwende das korrekte Datum (heute, morgen, etc.) und die genannte Uhrzeit im Format 'YYYY-MM-DDTHH:MM:SS'.
5.  **duration_minutes**: Schätze die Dauer als INTEGER (Ganzzahl), wenn keine angegeben ist. Eine Standard-Besprechung dauert 60, ein kurzer Anruf 15, Sport 75. Dieses Feld ist PFLICHT.
6.  **priority**: Leite die Priorität als INTEGER zwischen 1 und 5 ab. "dringend", "wichtig" -> 1. Standard -> 3.
7.  **preferred_time_block**: Leite die Tageszeit ab. Wenn keine Präferenz genannt wird, MUSS es `null` sein. Erlaubte Werte: "morning", "afternoon", "evening".
8.  **is_interruptible**: Setze dieses Feld immer auf `false`.
9.  **required_location**: Setze dieses Feld immer auf `null`.

**Beispiel:**
Benutzer-Text: "Ich muss morgen Nachmittag dringend einkaufen gehen, dauert ca. eine Stunde"
Erwartetes JSON:
{{
  "id": "llm-event-placeholder",
  "name": "Einkaufen gehen",
  "type": "flexible_task",
  "duration_minutes": 60,
  "fixed_start_time": null,
  "is_interruptible": false,
  "priority": 1,
  "preferred_time_block": "afternoon",
  "required_location": null
}}

**JSON-Schema, dem du folgen MUSST:**
{event_schema}
"""
    raw_response_text = ""
    try:
        response = model.generate_content(
            [system_prompt, "Benutzer-Text: " + task_text],
            generation_config={"response_mime_type": "application/json"}
        )
        raw_response_text = response.text
        
        event_data = json.loads(raw_response_text)
        
        # --- FINALER, SEHR ROBUSTER BEREINIGUNGS-SCHRITT ---
        # Korrigiert häufige LLM-Fehler (z.B. Zahlen als Strings, Enum-Fehler), bevor die Validierung stattfindet.
        
        # 1. Zahlen umwandeln
        for key in ['priority', 'duration_minutes']:
            if key in event_data and event_data[key] is not None:
                try:
                    event_data[key] = int(event_data[key])
                except (ValueError, TypeError):
                     # Lässt den Validierungsfehler bewusst zu, um das Problem zu sehen
                    pass

        # 2. Leere Strings in None umwandeln, was Pydantic erwartet
        for key, value in event_data.items():
            if value == "":
                event_data[key] = None
        
        # 3. Enum-Werte normalisieren
        if 'type' in event_data and isinstance(event_data.get('type'), str):
            event_data['type'] = event_data['type'].lower().strip()
        
        if 'preferred_time_block' in event_data and isinstance(event_data.get('preferred_time_block'), str):
            event_data['preferred_time_block'] = event_data['preferred_time_block'].lower().strip()
        # -------------------------------------------

        event_data['id'] = f"llm-event-{int(datetime.now().timestamp())}"
        
        # Finale Validierung mit dem bereinigten Objekt
        parsed_event = Event(**event_data)
        
        return parsed_event
    
    except ValidationError as e:
        print("\n--- PYDANTIC VALIDATION ERROR ---")
        print(f"Das vom LLM generierte JSON ist valide, aber passt nicht zum Datenmodell: {e}")
        print("\nRohe Antwort der KI, die den Fehler verursacht hat:")
        print(raw_response_text)
        print("---------------------------------\n")
        return None

    except Exception as e:
        print(f"\n--- ALLGEMEINER FEHLER BEI DER GEMINI ANALYSE ---")
        print(f"Fehler: {e}")
        print("\nRohe Antwort der KI, die den Fehler verursacht hat:")
        print(raw_response_text)
        print("----------------------------------------------\n")
        return None