# MODELS (FEATURE 80 - PREDICTIVE ENGINE)
# - Fügt Modelle für `ProactiveSuggestion` und `SuggestionResponse` hinzu,
#   um proaktive Vorschläge an das Frontend zu senden.
# - Enthält alle Modelle, die für die integrierte Main-API benötigt werden.

from pydantic import BaseModel, Field, EmailStr
from datetime import datetime, date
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
    planning_window_start_day: int = Field(0, description="Tage-Offset vom heutigen Tag, ab dem diese flexible Aufgabe geplant werden soll (z.B. 7 für 'nächste Woche').")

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
    conflicting_time: datetime = Field(..., description="Der Zeitpunkt, zu dem der Konflikt auftritt.")

class ResolutionSuggestion(BaseModel):
    suggestion_text: str = Field(..., description="Ein für den Nutzer lesbarer Vorschlag.")
    action: str = Field(..., description="Der Aktionstyp, z.B. 'reschedule_event'.")
    payload: dict = Field(..., description="Die Daten, die zur Ausführung der Aktion benötigt werden.")

class SchedulingConflictResponse(BaseModel):
    message: str
    conflicting_events: List[ConflictInfo]
    suggestions: List[ResolutionSuggestion]

class ResolveConflictRequest(BaseModel):
    original_request: SchedulingRequest
    chosen_suggestion: ResolutionSuggestion

# =========================================================
# 6. MODELLE FÜR MEHRDEUTIGKEITEN
# =========================================================

class EventChoice(BaseModel):
    choice_id: str = Field(..., description="Eindeutige ID für diese Wahlmöglichkeit.")
    description: str = Field(..., description="Für den Nutzer lesbare Beschreibung der Option.")
    event_data: Event = Field(..., description="Die vollständigen Event-Daten für diese Option.")

class EventChoiceGroup(BaseModel):
    group_id: str = Field(..., description="Eindeutige ID für die Entscheidungsgruppe.")
    title: str = Field(..., description="Titel für die Auswahl, z.B. 'Wähle deine Analysis-Übungsgruppe'.")
    choices: List[EventChoice] = Field(..., description="Die Liste der verfügbaren Optionen.")

class FileParseResponse(BaseModel):
    unambiguous_events: List[Event] = Field(..., description="Eindeutige Termine, die direkt geplant werden können.")
    choices_to_make: List[EventChoiceGroup] = Field(..., description="Gruppen von Entscheidungen, die der Nutzer treffen muss.")


# =========================================================
# 7. NEU (FEATURE 80): MODELLE FÜR PROAKTIVE VORSCHLÄGE
# =========================================================

class ProactiveSuggestion(BaseModel):
    """
    Stellt einen einzelnen, intelligenten Vorschlag dar, den die App dem Nutzer
    proaktiv machen kann. Enthält alle Daten, um den Vorschlag mit einem Klick
    umzusetzen.
    """
    suggestion_id: str = Field(..., description="Eindeutige ID für diesen Vorschlag.")
    title: str = Field(..., description="Kurzer Titel für den Vorschlag, z.B. 'Wiederkehrendes Training?'")
    description: str = Field(..., description="Eine für den Nutzer lesbare Erklärung, warum dieser Vorschlag gemacht wird.")
    event_to_schedule: Event = Field(..., description="Das vollständige Event-Objekt, das geplant werden würde, wenn der Nutzer zustimmt.")

class SuggestionResponse(BaseModel):
    """
    Die API-Antwort für den /suggestions Endpunkt.
    """
    suggestions: List[ProactiveSuggestion]
