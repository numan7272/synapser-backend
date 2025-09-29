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
# APP INITIALISIERUNG
# =========================================================
app = FastAPI(
    title="Synapser Scheduling API",
    description="API zur intelligenten Optimierung von Tagesplänen mit Constraint Solving und KI."
)

# Temporärer In-Memory-Cache für den zuletzt erstellten Plan
# In einer echten App würde dies über eine User-ID in einer Datenbank laufen.
latest_schedule_cache: List[ScheduledSlot] = []

# =========================================================
# BESTEHENDE ENDPUNKTE
# =========================================================

@app.post(
    "/schedule/optimize",
    response_model=SchedulingResponse,
    summary="Optimiert einen Tagesplan (MVP-Endpunkt)"
)
async def optimize_schedule(events: List[Event]):
    if not events:
        return SchedulingResponse(schedule=[], explanation="Der Plan ist leer.")

    optimized_slots = generate_optimized_schedule(events)
    if not optimized_slots:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")
    
    explanation = await generate_schedule_explanation(optimized_slots)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post(
    "/schedule/add-with-ai",
    response_model=SchedulingResponse,
    summary="Fügt eine Aufgabe mittels KI hinzu und plant den Tag neu"
)
async def add_with_ai(request: SchedulingRequest):
    newly_parsed_events = await parse_task_with_gemini(request.new_task_text)
    if not newly_parsed_events:
        raise HTTPException(status_code=400, detail="Die KI konnte die Aufgabe nicht verstehen oder verarbeiten. Bitte formulieren Sie die Anfrage klarer.")
    
    all_events = request.current_events + newly_parsed_events
    optimized_slots = generate_optimized_schedule(all_events)
    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")

    # NEU: Speichere den erfolgreichen Plan im Cache
    global latest_schedule_cache
    latest_schedule_cache = optimized_slots

    explanation = await generate_schedule_explanation(optimized_slots, request.new_task_text)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

# =========================================================
# NEU (FEATURE 24): AUTOMATION ENDPUNKT
# =========================================================

@app.post(
    "/automation/get-sleep-time",
    response_model=SleepTimeResponse,
    summary="Gibt eine empfohlene Schlafenszeit basierend auf dem Plan zurück"
)
async def get_sleep_time():
    """
    Analysiert den zuletzt generierten Plan, findet den ersten Termin des Tages
    und berechnet eine empfohlene Schlafenszeit für den Vorabend.
    Nimmt 8.5 Stunden als optimale Schlafdauer an.
    """
    if not latest_schedule_cache:
        raise HTTPException(status_code=404, detail="Kein aktiver Plan gefunden. Bitte erstelle zuerst einen Plan.")

    # Sortiere den Plan, um sicher den ersten Termin zu finden
    sorted_schedule = sorted(latest_schedule_cache, key=lambda x: x.start_time)
    first_event = sorted_schedule[0]
    
    # Berechne die empfohlene Schlafenszeit
    required_sleep_hours = 8.5
    recommended_sleep_time = first_event.start_time - timedelta(hours=required_sleep_hours)

    return SleepTimeResponse(
        first_event_name=first_event.name,
        first_event_start_time=first_event.start_time,
        recommended_sleep_time=recommended_sleep_time,
        required_sleep_duration_hours=required_sleep_hours
    )
