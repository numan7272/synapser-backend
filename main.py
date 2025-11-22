# MAIN API (FINAL VERSION - WINDOWS FIX)
# - Logging auf Konsole konfiguriert.
# - Async/Await für Scheduler korrekt implementiert.
# - Korrekte Reihenfolge der Definitionen.

import logging
import os
import sys
import uvicorn
import json
from fastapi import FastAPI, HTTPException, Depends, APIRouter, File, UploadFile, Form
from fastapi.security import OAuth2PasswordRequestForm
from typing import List
from datetime import datetime

from models import (
    Event, SchedulingRequest, SchedulingResponse, UserCreate, UserProfile, Token, OnboardingRequest, UserInDB,
    SchedulingConflictResponse, ConflictInfo, ResolutionSuggestion, ResolveConflictRequest, TaskType,
    SuggestionResponse
)
from scheduler import generate_optimized_schedule
from llm_interface import (
    parse_task_with_gemini, generate_schedule_explanation, generate_conflict_resolution_suggestions,
    parse_schedule_from_file
)
import firebase_service
from suggestion_service import generate_proactive_suggestions
from auth_service import (
    get_password_hash, create_access_token, get_current_user, verify_password
)

# --- LOGGING KONFIGURATION (ERZWUNGEN) ---
# Wir konfigurieren den Root-Logger direkt auf stdout
try:
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    # Handler erstellen, der auf sys.stdout schreibt
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    handler.setFormatter(formatter)

    # Alte Handler entfernen (falls vorhanden) und neuen hinzufügen
    if root_logger.hasHandlers():
        root_logger.handlers.clear()
    root_logger.addHandler(handler)

    # Speziell Uvicorn Logger anpassen
    logging.getLogger("uvicorn.access").handlers = [handler]
    logging.getLogger("uvicorn.error").handlers = [handler]
except Exception as e:
    print(f"Fehler beim Logging-Setup: {e}")

logger = logging.getLogger(__name__)

app = FastAPI(title="Synapser Scheduling API")

# =========================================================
# AUTHENTIFIZIERUNGS-ROUTER
# =========================================================
auth_router = APIRouter(prefix="/auth", tags=["Authentication"])

@auth_router.post("/register", response_model=UserProfile)
async def register_user(user: UserCreate):
    """Registriert einen neuen Nutzer in Firebase."""
    user_email_lower = user.email.lower()
    existing_user = firebase_service.get_document("users", user_email_lower)
    if existing_user:
        raise HTTPException(status_code=400, detail="E-Mail-Adresse bereits registriert.")
    
    hashed_password = get_password_hash(user.password)
    user_in_db = UserInDB(
        user_id=user_email_lower,
        email=user_email_lower,
        home_location="Nicht festgelegt",
        hashed_password=hashed_password
    )
    user_data_to_save = user_in_db.model_dump()
    firebase_service.save_document("users", user_email_lower, user_data_to_save)
    return UserProfile(**user_in_db.model_dump())

@auth_router.post("/login", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    """Loggt einen Nutzer ein und gibt ein JWT-Token zurück."""
    user_email = form_data.username.lower()
    user_data = firebase_service.get_document("users", user_email)
    if not user_data or not verify_password(form_data.password, user_data.get("hashed_password")):
        raise HTTPException(
            status_code=401,
            detail="Falsche E-Mail-Adresse oder Passwort.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(data={"sub": user_email})
    return {"access_token": access_token, "token_type": "bearer"}

# =========================================================
# GESCHÜTZTE API-ENDPUNKTE
# =========================================================
protected_router = APIRouter(dependencies=[Depends(get_current_user)], tags=["Protected Endpoints"])

@protected_router.post("/onboarding/submit", response_model=UserProfile)
async def submit_onboarding(request: OnboardingRequest, current_user: UserProfile = Depends(get_current_user)):
    """Aktualisiert das Profil des eingeloggten Nutzers mit Onboarding-Daten."""
    user_data = firebase_service.get_document("users", current_user.user_id)
    if not user_data:
        raise HTTPException(status_code=404, detail="Nutzer nicht gefunden.")
    profile_updates = request.model_dump(exclude_unset=True)
    user_data.update(profile_updates)
    firebase_service.save_document("users", current_user.user_id, user_data)
    if "hashed_password" in user_data:
        del user_data["hashed_password"]
    return UserProfile(**user_data)

@protected_router.post("/schedule/import-file", response_model=SchedulingResponse)
async def import_schedule_file(
    current_events_str: str = Form("[]", description="Ein JSON-String von bereits im Frontend vorhandenen Events."),
    file: UploadFile = File(...), 
    current_user: UserProfile = Depends(get_current_user)
):
    """
    Analysiert eine hochgeladene Stundenplan-Datei.
    """
    logger.info(f"Stundenplan-Upload für Nutzer {current_user.user_id} erhalten: {file.filename}")
    
    contents = await file.read()
    extracted_events = await parse_schedule_from_file(contents)
    if not extracted_events:
        logger.error(f"KI konnte keine Termine aus der Datei für Nutzer {current_user.user_id} extrahieren.")
        raise HTTPException(status_code=400, detail="Die KI konnte keine Termine aus der Datei erkennen.")

    try:
        current_events_data = json.loads(current_events_str)
        current_events = [Event(**event_data) for event_data in current_events_data]
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Ungültiges JSON-Format für 'current_events_str'.")

    all_events = current_events + extracted_events
    
    # WICHTIG: await verwenden!
    schedule_result = await generate_optimized_schedule(all_events, current_user.home_location)

    if schedule_result and schedule_result.get("status") == "conflict":
        conflicting_events = schedule_result["conflicting_events"]
        import_request_text = f"Import von {len(extracted_events)} Terminen aus {file.filename}"
        suggestions = await generate_conflict_resolution_suggestions(
            conflicting_events=conflicting_events,
            newly_requested_task=import_request_text,
            profile=current_user
        )
        conflict_info = [
            ConflictInfo(event_id=event.id, name=event.name, conflicting_time=event.fixed_start_time) 
            for event in conflicting_events if event.fixed_start_time
        ]
        conflict_response = SchedulingConflictResponse(
            message="Planungskonflikt: Die importierten Termine konnten nicht alle platziert werden.",
            conflicting_events=conflict_info,
            suggestions=suggestions
        )
        raise HTTPException(status_code=409, detail=conflict_response.model_dump(mode='json'))

    if schedule_result and schedule_result.get("status") == "success":
        optimized_slots = schedule_result["schedule"]
        slots_data = [slot.model_dump() for slot in optimized_slots]
        firebase_service.add_to_history(current_user.user_id, slots_data)
        explanation = await generate_schedule_explanation(optimized_slots, f"deinen importierten Stundenplan ({file.filename})", profile=current_user)
        return SchedulingResponse(schedule=optimized_slots, explanation=explanation)
    
    raise HTTPException(status_code=500, detail="Ein unerwarteter Fehler im Scheduler ist aufgetreten.")


@protected_router.post("/schedule/add-with-ai", response_model=SchedulingResponse)
async def add_with_ai(request: SchedulingRequest, current_user: UserProfile = Depends(get_current_user)):
    """Fügt eine Aufgabe mittels KI hinzu. Erfordert Authentifizierung."""
    
    has_location_task = any(e.required_location for e in request.current_events)
    if "ort" in request.new_task_text.lower() or "nach" in request.new_task_text.lower():
         has_location_task = True
    if has_location_task and (not current_user.home_location or current_user.home_location == "Nicht festgelegt"):
        raise HTTPException(status_code=400, detail="Bitte lege zuerst deinen Heimatstandort im Profil fest, um standortbasierte Aufgaben zu planen.")

    parsing_result = await parse_task_with_gemini(request.new_task_text, profile=current_user)
    if not parsing_result["success"]:
        raise HTTPException(status_code=400, detail=f"Fehler in der KI-Schnittstelle: {parsing_result['error']}")
    
    newly_parsed_events = parsing_result["events"]
    all_events = request.current_events + newly_parsed_events
    
    # WICHTIG: Hier wurde await hinzugefügt!
    schedule_result = await generate_optimized_schedule(all_events, current_user.home_location)

    if schedule_result.get("status") == "conflict":
        conflicting_events = schedule_result["conflicting_events"]
        suggestions = await generate_conflict_resolution_suggestions(
            conflicting_events=conflicting_events,
            newly_requested_task=request.new_task_text,
            profile=current_user
        )
        conflict_info = [
            ConflictInfo(event_id=event.id, name=event.name, conflicting_time=event.fixed_start_time) 
            for event in conflicting_events if event.fixed_start_time
        ]
        conflict_response = SchedulingConflictResponse(
            message="Planungskonflikt: Die Aufgabe konnte nicht automatisch platziert werden.",
            conflicting_events=conflict_info,
            suggestions=suggestions
        )
        raise HTTPException(status_code=409, detail=conflict_response.model_dump(mode='json'))

    if schedule_result.get("status") == "success":
        optimized_slots = schedule_result["schedule"]
        slots_data = [slot.model_dump() for slot in optimized_slots]
        firebase_service.add_to_history(current_user.user_id, slots_data)
        explanation = await generate_schedule_explanation(optimized_slots, request.new_task_text, profile=current_user)
        return SchedulingResponse(schedule=optimized_slots, explanation=explanation)
    
    raise HTTPException(status_code=500, detail="Ein unerwarteter Fehler im Scheduler ist aufgetreten.")

@protected_router.post("/schedule/resolve-conflict", response_model=SchedulingResponse)
async def resolve_conflict(request: ResolveConflictRequest, current_user: UserProfile = Depends(get_current_user)):
    """
    Nimmt die Entscheidung des Nutzers entgegen und startet den Planungs-Algorithmus erneut.
    """
    original_req = request.original_request
    suggestion = request.chosen_suggestion

    parsing_result = await parse_task_with_gemini(original_req.new_task_text, profile=current_user)
    if not parsing_result["success"]:
        raise HTTPException(status_code=400, detail="Die ursprüngliche Aufgabe konnte nicht erneut analysiert werden.")

    newly_parsed_events = parsing_result["events"]
    all_events = original_req.current_events + newly_parsed_events

    if suggestion.action == "reschedule_event":
        event_id_to_move = suggestion.payload.get("event_id")
        new_start_time_str = suggestion.payload.get("new_start_time")
        if not event_id_to_move or not new_start_time_str:
            raise HTTPException(status_code=400, detail="Ungültiges Payload für 'reschedule' Aktion.")
        
        event_found = False
        for event in all_events:
            if event.id == event_id_to_move:
                event.fixed_start_time = datetime.fromisoformat(new_start_time_str)
                event.type = TaskType.APPOINTMENT
                event_found = True
                break
        if not event_found:
            raise HTTPException(status_code=404, detail=f"Event mit ID '{event_id_to_move}' nicht gefunden.")
    else:
        raise HTTPException(status_code=400, detail=f"Aktion '{suggestion.action}' wird nicht unterstützt.")

    # WICHTIG: Hier wurde await hinzugefügt!
    schedule_result = await generate_optimized_schedule(all_events, current_user.home_location)
    
    if schedule_result["status"] == "success":
        optimized_slots = schedule_result["schedule"]
        slots_data = [slot.model_dump() for slot in optimized_slots]
        firebase_service.add_to_history(current_user.user_id, slots_data)
        explanation = await generate_schedule_explanation(optimized_slots, f"Konflikt gelöst: {original_req.new_task_text}", profile=current_user)
        return SchedulingResponse(schedule=optimized_slots, explanation=explanation)
    else:
        raise HTTPException(status_code=409, detail="Die gewählte Lösung hat ebenfalls zu einem Konflikt geführt.")

@protected_router.get("/suggestions", response_model=SuggestionResponse)
async def get_suggestions(current_user: UserProfile = Depends(get_current_user)):
    """
    Analysiert die Planungshistorie des Nutzers und gibt proaktive Vorschläge zurück.
    """
    logger.info(f"Anfrage für /suggestions von Nutzer '{current_user.user_id}' erhalten.")
    history_data = firebase_service.get_user_history(current_user.user_id)
    if not history_data:
        return SuggestionResponse(suggestions=[])
    suggestions = generate_proactive_suggestions(profile=current_user, history_data=history_data)
    return SuggestionResponse(suggestions=suggestions)

@protected_router.get("/me", response_model=UserProfile)
async def read_users_me(current_user: UserProfile = Depends(get_current_user)):
    """Gibt das Profil des aktuell eingeloggten Nutzers zurück."""
    return current_user

# =========================================================
# APP-KONFIGURATION
# =========================================================
app.include_router(auth_router)
app.include_router(protected_router)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)