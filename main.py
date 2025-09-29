# MAIN API (RELEASE V2.0.0)
# - Robustes Logging in eine Datei implementiert
# - 'home_location' als optionaler API-Parameter hinzugefügt
# - Alle Endpunkte (Planung, KI, Automation) sind integriert

import logging
from fastapi import FastAPI, HTTPException
from typing import List
from datetime import timedelta

# Importiere alle notwendigen Modelle
from models import (
    Event, 
    ScheduledSlot, 
    SchedulingRequest, 
    SchedulingResponse, 
    SleepTimeResponse
)
from scheduler import generate_optimized_schedule
from llm_interface import parse_task_with_gemini, generate_schedule_explanation

# =========================================================
# 1. LOGGING & APP INITIALISIERUNG
# =========================================================

# Richte ein einfaches Logging ein, das in eine Datei schreibt
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    filename='synapser_api.log', # Name der Log-Datei
    filemode='a' # 'a' für append (anhängen)
)

# Definiere einen Logger für diese Anwendung
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Synapser Scheduling API",
    description="API zur intelligenten Optimierung von Tagesplänen (v2.0.0)"
)

# Temporärer In-Memory-Cache für den zuletzt erstellten Plan
latest_schedule_cache: List[ScheduledSlot] = []

# =========================================================
# 2. API ENDPUNKTE
# =========================================================

@app.post(
    "/schedule/optimize",
    response_model=SchedulingResponse,
    summary="Optimiert einen Tagesplan (MVP-Endpunkt)"
)
async def optimize_schedule(request: SchedulingRequest):
    logger.info(f"Anfrage für /schedule/optimize erhalten mit {len(request.current_events)} Events.")
    if not request.current_events:
        return SchedulingResponse(schedule=[], explanation="Der Plan ist leer.")

    optimized_slots = generate_optimized_schedule(request.current_events, request.home_location)
    if not optimized_slots:
        logger.error("Der Solver konnte keine Lösung für die optimize-Anfrage finden.")
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")
    
    explanation = await generate_schedule_explanation(optimized_slots)
    logger.info("Plan erfolgreich optimiert und Erklärung generiert.")
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post(
    "/schedule/add-with-ai",
    response_model=SchedulingResponse,
    summary="Fügt eine Aufgabe mittels KI hinzu und plant den Tag neu"
)
async def add_with_ai(request: SchedulingRequest):
    logger.info(f"Anfrage für /add-with-ai erhalten. Text: '{request.new_task_text}'")
    newly_parsed_events = await parse_task_with_gemini(request.new_task_text)
    if not newly_parsed_events:
        logger.warning(f"Die KI konnte keine Events aus dem Text extrahieren: '{request.new_task_text}'")
        raise HTTPException(status_code=400, detail="Die KI konnte die Aufgabe nicht verstehen oder verarbeiten.")
    
    all_events = request.current_events + newly_parsed_events
    optimized_slots = generate_optimized_schedule(all_events, request.home_location)
    if optimized_slots is None:
        logger.error("Der Solver konnte keine Lösung für die add-with-ai-Anfrage finden.")
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")

    # Speichere den erfolgreichen Plan im Cache
    global latest_schedule_cache
    latest_schedule_cache = optimized_slots
    logger.info(f"Neuer Plan mit {len(optimized_slots)} Einträgen wurde im Cache gespeichert.")

    explanation = await generate_schedule_explanation(optimized_slots, request.new_task_text)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post(
    "/automation/get-sleep-time",
    response_model=SleepTimeResponse,
    summary="Gibt eine empfohlene Schlafenszeit basierend auf dem Plan zurück"
)
async def get_sleep_time():
    """
    Analysiert den zuletzt generierten Plan und berechnet eine empfohlene Schlafenszeit.
    """
    logger.info("Anfrage für /automation/get-sleep-time erhalten.")
    if not latest_schedule_cache:
        logger.warning("Anfrage für Schlafenszeit, aber kein Plan im Cache gefunden.")
        raise HTTPException(status_code=404, detail="Kein aktiver Plan gefunden.")

    sorted_schedule = sorted(latest_schedule_cache, key=lambda x: x.start_time)
    first_event = sorted_schedule[0]
    
    required_sleep_hours = 8.5
    recommended_sleep_time = first_event.start_time - timedelta(hours=required_sleep_hours)
    
    logger.info(f"Empfohlene Schlafenszeit berechnet: {recommended_sleep_time}")
    return SleepTimeResponse(
        first_event_name=first_event.name,
        first_event_start_time=first_event.start_time,
        recommended_sleep_time=recommended_sleep_time,
        required_sleep_duration_hours=required_sleep_hours
    )

