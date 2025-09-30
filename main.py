# MAIN API (VOLLSTÄNDIG MIT ALLEN FEATURES)
# Enthält jetzt alle Endpunkte: Onboarding, Planung, KI, Automation, OCR-Import und Vorschläge.

import logging
from fastapi import FastAPI, HTTPException, File, UploadFile, Form
from typing import List
from datetime import timedelta

from models import (
    Event, 
    ScheduledSlot, 
    SchedulingRequest, 
    SchedulingResponse, 
    SleepTimeResponse,
    OnboardingRequest,
    UserProfile
)
from scheduler import generate_optimized_schedule
from llm_interface import parse_task_with_gemini, generate_schedule_explanation, parse_schedule_from_file
# Importiere ALLE Service-Funktionen
from user_context_service import save_user_profile, get_user_profile, add_to_history, get_history
from suggestion_service import generate_proactive_suggestions

# --- Logging und App-Initialisierung ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', filename='synapser_api.log', filemode='a')
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Synapser Scheduling API",
    description="API zur intelligenten Optimierung von Tagesplänen (v2.0.0)"
)

latest_schedule_cache: List[ScheduledSlot] = []

# --- Hilfsfunktion ---
def _get_user_profile_or_raise(user_id: str) -> UserProfile:
    profile = get_user_profile(user_id)
    if not profile:
        logger.warning(f"Kein Profil für Nutzer-ID {user_id} gefunden.")
        raise HTTPException(status_code=404, detail=f"Kein Profil für Nutzer-ID {user_id} gefunden. Bitte zuerst Onboarding durchführen.")
    return profile

# =========================================================
# API ENDPUNKTE
# =========================================================

@app.post("/onboarding/submit", status_code=204, summary="Speichert die Nutzerpräferenzen")
async def submit_onboarding(request: OnboardingRequest):
    logger.info(f"Onboarding-Daten für Nutzer {request.user_id} erhalten.")
    user_profile = UserProfile(**request.model_dump())
    save_user_profile(user_profile)
    logger.info(f"Profil für Nutzer {request.user_id} erfolgreich gespeichert.")
    return

@app.post("/schedule/import-file", response_model=SchedulingResponse, summary="Analysiert eine Stundenplan-Datei")
async def import_schedule_file(user_id: str = Form(...), file: UploadFile = File(...)):
    logger.info(f"Stundenplan-Upload für Nutzer {user_id} erhalten: {file.filename}")
    profile = _get_user_profile_or_raise(user_id)
    contents = await file.read()
    extracted_events = await parse_schedule_from_file(contents)
    if not extracted_events:
        raise HTTPException(status_code=400, detail="Die KI konnte keine Termine aus der Datei erkennen.")
    
    optimized_slots = generate_optimized_schedule(extracted_events, profile.home_location)
    if not optimized_slots:
        raise HTTPException(status_code=409, detail="Keine gültige Planung für die extrahierten Termine möglich.")

    global latest_schedule_cache
    latest_schedule_cache = optimized_slots
    add_to_history(user_id, optimized_slots) # Speichere auch importierte Pläne

    explanation = await generate_schedule_explanation(optimized_slots, "deinen importierten Stundenplan", profile)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post("/schedule/add-with-ai", response_model=SchedulingResponse, summary="Fügt eine Aufgabe mittels KI hinzu")
async def add_with_ai(request: SchedulingRequest):
    logger.info(f"Anfrage für /add-with-ai von Nutzer {request.user_id} erhalten.")
    profile = _get_user_profile_or_raise(request.user_id)
    
    newly_parsed_events = await parse_task_with_gemini(request.new_task_text, profile=profile)
    if not newly_parsed_events:
        raise HTTPException(status_code=400, detail="Die KI konnte die Aufgabe nicht verstehen oder verarbeiten.")
    
    all_events = request.current_events + newly_parsed_events
    optimized_slots = generate_optimized_schedule(all_events, profile.home_location)
    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")

    global latest_schedule_cache
    latest_schedule_cache = optimized_slots
    add_to_history(request.user_id, optimized_slots) # Speichere den Plan in der Historie

    explanation = await generate_schedule_explanation(optimized_slots, request.new_task_text, profile=profile)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.get("/suggestions/{user_id}", response_model=List[str], summary="Generiert proaktive Vorschläge")
async def get_suggestions(user_id: str):
    logger.info(f"Vorschlags-Anfrage für Nutzer {user_id} erhalten.")
    profile = _get_user_profile_or_raise(user_id)
    
    history = get_history(user_id)
    if not history:
        return []
        
    suggestions = generate_proactive_suggestions(profile, history)
    
    logger.info(f"{len(suggestions)} Vorschläge für Nutzer {user_id} generiert.")
    return suggestions

@app.post("/schedule/optimize", response_model=SchedulingResponse, summary="Optimiert einen Tagesplan")
async def optimize_schedule(request: SchedulingRequest):
    profile = _get_user_profile_or_raise(request.user_id)
    optimized_slots = generate_optimized_schedule(request.current_events, profile.home_location)
    if not optimized_slots:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")
    
    add_to_history(request.user_id, optimized_slots) # Speichere auch hier den Plan
    
    explanation = await generate_schedule_explanation(optimized_slots, profile=profile)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post("/automation/get-sleep-time", response_model=SleepTimeResponse, summary="Gibt empfohlene Schlafenszeit zurück")
async def get_sleep_time():
    if not latest_schedule_cache:
        raise HTTPException(status_code=404, detail="Kein aktiver Plan gefunden.")
    sorted_schedule = sorted(latest_schedule_cache, key=lambda x: x.start_time)
    first_event = sorted_schedule[0]
    required_sleep_hours = 8.5
    recommended_sleep_time = first_event.start_time - timedelta(hours=required_sleep_hours)
    return SleepTimeResponse(first_event_name=first_event.name, first_event_start_time=first_event.start_time, recommended_sleep_time=recommended_sleep_time, required_sleep_duration_hours=required_sleep_hours)
