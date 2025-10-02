# MODELS (FEATURE 51 - MIT AUTHENTIFIZIERUNG)
# - Fügt Modelle für User-Erstellung, Login, Tokens und ein erweitertes UserProfile hinzu.
# - Bereinigt das SchedulingRequest-Modell, da die user_id jetzt aus dem Token kommt.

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

class ScheduledSlot(BaseModel):
    event_id: str
    name: str
    start_time: datetime
    end_time: datetime

# =========================================================
# 3. API-REQUEST & RESPONSE-MODELLE
# =========================================================

class SchedulingRequest(BaseModel):
    # user_id wird entfernt, da wir sie aus dem sicheren Token bekommen.
    current_events: List[Event] = []
    new_task_text: str = ""

class SchedulingResponse(BaseModel):
    schedule: List[ScheduledSlot]
    explanation: str

class SleepTimeResponse(BaseModel):
    first_event_name: str
    first_event_start_time: datetime
    recommended_sleep_time: datetime
    required_sleep_duration_hours: float

# =========================================================
# 4. AUTHENTIFIZIERUNG & NUTZERPROFIL-MODELLE (NEU/AKTUALISIERT)
# =========================================================

class UserCreate(BaseModel):
    """Datenmodell für die Nutzer-Registrierung."""
    email: EmailStr
    password: str = Field(..., min_length=8)

class UserProfile(BaseModel):
    """
    Das öffentliche Nutzerprofil. Enthält keine sensiblen Daten.
    Dies ist das Modell, das an den Client zurückgegeben wird.
    """
    user_id: str = Field(..., description="Die E-Mail des Nutzers, dient als eindeutige ID.")
    email: EmailStr
    occupation: Optional[str] = None
    hobbies: List[str] = []
    work_hours: Optional[str] = None
    home_location: str

class UserInDB(UserProfile):
    """
    Erweitert das UserProfile um das gehashte Passwort.
    Dieses Modell wird NUR intern im Backend verwendet und niemals an den Client gesendet.
    """
    hashed_password: str

class OnboardingRequest(BaseModel):
    """
    Definiert die Daten, die das Frontend beim Onboarding sendet, um ein Profil zu aktualisieren.
    Die user_id wird nicht benötigt, da sie aus dem Token des eingeloggten Nutzers kommt.
    """
    occupation: Optional[str] = None
    hobbies: List[str] = []
    work_hours: Optional[str] = None
    home_location: str
    
class Token(BaseModel):
    """Datenmodell für das Access Token, das an den Client gesendet wird."""
    access_token: str
    token_type: str

class TokenData(BaseModel):
    """Interne Datenstruktur, um die im JWT-Token gespeicherten Informationen zu validieren."""
    user_id: Optional[str] = None

