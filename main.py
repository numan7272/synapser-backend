# MAIN API (FEATURE 51 - KORRIGIERT)
# - Korrigiert den Bug im /auth/register Endpunkt, der das falsche Datenmodell zurückgegeben hat.

import logging
from fastapi import FastAPI, HTTPException, Depends, APIRouter
from fastapi.security import OAuth2PasswordRequestForm
from typing import List

from models import (
    SchedulingRequest, SchedulingResponse, UserCreate, UserProfile, Token, OnboardingRequest, UserInDB
)
from scheduler import generate_optimized_schedule
from llm_interface import parse_task_with_gemini, generate_schedule_explanation
import firebase_service
from auth_service import (
    get_password_hash, create_access_token, get_current_user, verify_password
)

# --- Logging und App-Initialisierung ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', filename='synapser_api.log', filemode='a')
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
    
    # KORREKTUR: Gebe explizit das öffentliche UserProfile-Modell zurück.
    # Pydantic erstellt hier eine saubere Instanz ohne das 'hashed_password'-Feld.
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


@protected_router.post("/schedule/add-with-ai", response_model=SchedulingResponse)
async def add_with_ai(request: SchedulingRequest, current_user: UserProfile = Depends(get_current_user)):
    """Fügt eine Aufgabe mittels KI hinzu. Erfordert Authentifizierung."""
    newly_parsed_events = await parse_task_with_gemini(request.new_task_text, profile=current_user)
    if not newly_parsed_events:
        raise HTTPException(status_code=400, detail="Die KI konnte die Aufgabe nicht verstehen.")
    
    all_events = request.current_events + newly_parsed_events
    optimized_slots = generate_optimized_schedule(all_events, current_user.home_location)
    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")

    slots_data = [slot.model_dump(mode='json') for slot in optimized_slots]
    firebase_service.add_to_history(current_user.user_id, slots_data)

    explanation = await generate_schedule_explanation(optimized_slots, request.new_task_text, profile=current_user)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@protected_router.get("/me", response_model=UserProfile)
async def read_users_me(current_user: UserProfile = Depends(get_current_user)):
    """Gibt das Profil des aktuell eingeloggten Nutzers zurück."""
    return current_user

# =========================================================
# APP-KONFIGURATION
# =========================================================
app.include_router(auth_router)
app.include_router(protected_router)

