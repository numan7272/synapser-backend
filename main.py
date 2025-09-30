# MAIN API (FEATURE 41 - STUNDENPLAN-IMPORT)
# - Fügt den neuen /schedule/import-file Endpunkt hinzu, der Datei-Uploads verarbeitet.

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
# NEU: Import der neuen KI-Funktion
from llm_interface import parse_task_with_gemini, generate_schedule_explanation, parse_schedule_from_file
from user_context_service import save_user_profile, get_user_profile

# =========================================================
# 1. LOGGING & APP INITIALISIERUNG
# =========================================================
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', filename='synapser_api.log', filemode='a')
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Synapser Scheduling API",
    description="API zur intelligenten Optimierung von Tagesplänen (v2.0.0)"
)

latest_schedule_cache: List[ScheduledSlot] = []

# =========================================================
# 2. NEUER ENDPUNKT FÜR STUNDENPLAN-IMPORT
# =========================================================
@app.post(
    "/schedule/import-file",
    response_model=SchedulingResponse,
    summary="Analysiert eine Stundenplan-Datei (Bild/PDF) und plant die Woche"
)
async def import_schedule_file(user_id: str = Form(...), file: UploadFile = File(...)):
    """
    Empfängt eine Datei, extrahiert mit Gemini Vision die Termine
    und erstellt einen Plan.
    """
    logger.info(f"Stundenplan-Upload für Nutzer {user_id} erhalten: {file.filename}")
    profile = get_user_profile(user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Nutzerprofil nicht gefunden.")

    # Lese den Datei-Inhalt
    contents = await file.read()

    # Rufe die neue KI-Funktion auf, um die Termine aus der Datei zu extrahieren
    extracted_events = await parse_schedule_from_file(contents)
    if not extracted_events:
        logger.error("KI konnte keine Termine aus der hochgeladenen Datei extrahieren.")
        raise HTTPException(status_code=400, detail="Die KI konnte keine Termine aus der Datei erkennen.")

    # Erstelle einen Plan mit den extrahierten Terminen
    optimized_slots = generate_optimized_schedule(extracted_events, profile.home_location)
    if not optimized_slots:
        raise HTTPException(status_code=409, detail="Keine gültige Planung für die extrahierten Termine möglich.")

    global latest_schedule_cache
    latest_schedule_cache = optimized_slots

    explanation = await generate_schedule_explanation(optimized_slots, "deinen importierten Stundenplan", profile)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

# =========================================================
# 3. BESTEHENDE ENDPUNKTE
# =========================================================

@app.post("/onboarding/submit", status_code=204, summary="Speichert die Nutzerpräferenzen")
async def submit_onboarding(request: OnboardingRequest):
    logger.info(f"Onboarding-Daten für Nutzer {request.user_id} erhalten.")
    user_profile = UserProfile(**request.model_dump())
    save_user_profile(user_profile)
    logger.info(f"Profil für Nutzer {request.user_id} erfolgreich gespeichert.")
    return

@app.post(
    "/schedule/optimize",
    response_model=SchedulingResponse,
    summary="Optimiert einen Tagesplan basierend auf dem Nutzerprofil"
)
async def optimize_schedule(request: SchedulingRequest):
    logger.info(f"Anfrage für /schedule/optimize von Nutzer {request.user_id} erhalten.")
    profile = get_user_profile(request.user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Nutzerprofil nicht gefunden.")

    if not request.current_events:
        return SchedulingResponse(schedule=[], explanation="Der Plan ist leer.")

    optimized_slots = generate_optimized_schedule(request.current_events, profile.home_location)
    if not optimized_slots:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")
    
    explanation = await generate_schedule_explanation(optimized_slots, profile=profile)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post(
    "/schedule/add-with-ai",
    response_model=SchedulingResponse,
    summary="Fügt eine Aufgabe mittels KI hinzu und nutzt dabei den Nutzerkontext"
)
async def add_with_ai(request: SchedulingRequest):
    logger.info(f"Anfrage für /add-with-ai von Nutzer {request.user_id} erhalten.")
    profile = get_user_profile(request.user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Nutzerprofil nicht gefunden.")
    
    newly_parsed_events = await parse_task_with_gemini(request.new_task_text, profile=profile)
    if not newly_parsed_events:
        raise HTTPException(status_code=400, detail="Die KI konnte die Aufgabe nicht verstehen oder verarbeiten.")
    
    all_events = request.current_events + newly_parsed_events
    optimized_slots = generate_optimized_schedule(all_events, profile.home_location)
    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")

    global latest_schedule_cache
    latest_schedule_cache = optimized_slots

    explanation = await generate_schedule_explanation(optimized_slots, request.new_task_text, profile=profile)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post(
    "/automation/get-sleep-time",
    response_model=SleepTimeResponse,
    summary="Gibt eine empfohlene Schlafenszeit basierend auf dem Plan zurück"
)
async def get_sleep_time():
    logger.info("Anfrage für /automation/get-sleep-time erhalten.")
    if not latest_schedule_cache:
        raise HTTPException(status_code=404, detail="Kein aktiver Plan gefunden.")

    sorted_schedule = sorted(latest_schedule_cache, key=lambda x: x.start_time)
    first_event = sorted_schedule[0]
    
    required_sleep_hours = 8.5
    recommended_sleep_time = first_event.start_time - timedelta(hours=required_sleep_hours)
    
    return SleepTimeResponse(
        first_event_name=first_event.name,
        first_event_start_time=first_event.start_time,
        recommended_sleep_time=recommended_sleep_time,
        required_sleep_duration_hours=required_sleep_hours
    )
