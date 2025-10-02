# MODELS (FEATURE - PLANUNGSFENSTER)
# - Das `Event`-Modell wurde um `planning_window_start_day` erweitert, um den
#   frühestmöglichen Planungstag für flexible Aufgaben zu speichern.

from pydantic import BaseModel, Field, EmailStr
from datetime import datetime
from enum import Enum
from typing import List, Optional

# =========================================================
# 1. ENUMS
# =========================================================

class TaskType(str, Enum):
    TASK = "flexible_task"
    APPOINTMENT = "fixed_appointment"
    DRIVING = "driving_time"

class TimePreference(str, Enum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"

class TransportationMode(str, Enum):
    DRIVING = "driving"
    WALKING = "walking"
    BICYCLING = "bicycling"
    TRANSIT = "transit"

# =========================================================
# 2. KERNSYSTEM-MODELLE
# =========================================================

class Event(BaseModel):
    id: str = Field(..., description="Eindeutige ID für das Ereignis.")
    name: str = Field(..., description="Kurze Beschreibung der Aufgabe.")
    type: TaskType = Field(..., description="Typ der Aufgabe.")
    duration_minutes: int = Field(..., gt=0, description="Dauer in Minuten.")
    fixed_start_time: Optional[datetime] = None
    priority: int = Field(3, ge=1, le=5)
    preferred_time_block: Optional[TimePreference] = None
    required_location: Optional[str] = None
    is_weather_dependent: bool = False
    transportation_mode: Optional[TransportationMode] = None
    planning_window_start_day: Optional[int] = Field(None, description="Tages-Offset ab heute (0=heute), an dem die Planung für diese flexible Aufgabe beginnen darf.")

class ScheduledSlot(BaseModel):
    event_id: str
    name: str
    start_time: datetime
    end_time: datetime

# =========================================================
# 3. API-REQUEST & RESPONSE-MODELLE
# =========================================================

class SchedulingRequest(BaseModel):
    current_events: List[Event] = []
    new_task_text: str = ""

class SchedulingResponse(BaseModel):
    schedule: List[ScheduledSlot]
    explanation: str

# =========================================================
# 4. AUTHENTIFIZIERUNG & NUTZERPROFIL-MODELLE
# =========================================================

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)

class UserProfile(BaseModel):
    user_id: str = Field(..., description="Die E-Mail des Nutzers, dient als eindeutige ID.")
    email: EmailStr
    occupation: Optional[str] = None
    hobbies: List[str] = []
    work_hours: Optional[str] = None
    home_location: str

class UserInDB(UserProfile):
    hashed_password: str

class OnboardingRequest(BaseModel):
    occupation: Optional[str] = None
    hobbies: List[str] = []
    work_hours: Optional[str] = None
    home_location: str
    
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[str] = None

# =========================================================
# 5. INTERAKTIVE KONFLIKTLÖSUNG-MODELLE
# =========================================================

class ConflictInfo(BaseModel):
    event_id: str
    name: str
    conflicting_time: datetime

class ResolutionSuggestion(BaseModel):
    suggestion_text: str
    action: str
    payload: dict

class SchedulingConflictResponse(BaseModel):
    message: str
    conflicting_events: List[ConflictInfo]
    suggestions: List[ResolutionSuggestion]
    
class ResolveConflictRequest(BaseModel):
    original_request: SchedulingRequest
    chosen_suggestion: ResolutionSuggestion

