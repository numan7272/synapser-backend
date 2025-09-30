from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum
from typing import List

# =========================================================
# 1. ENUMS (Feste Auswahlmöglichkeiten)
# =========================================================

class TaskType(str, Enum):
    TASK = "flexible_task"
    APPOINTMENT = "fixed_appointment"
    DRIVING = "driving_time"

class TimePreference(str, Enum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"

# NEU: Enum für die verschiedenen Verkehrsmittel
class TransportationMode(str, Enum):
    DRIVING = "driving"     # Auto
    WALKING = "walking"     # Zu Fuß
    BICYCLING = "bicycling" # Fahrrad
    TRANSIT = "transit"     # Öffentliche Verkehrsmittel

# =========================================================
# 2. KERNSYSTEM-MODELLE
# =========================================================

class Event(BaseModel):
    id: str = Field(..., description="Eindeutige ID für das Ereignis.")
    name: str = Field(..., description="Kurze Beschreibung der Aufgabe.")
    type: TaskType = Field(..., description="Typ der Aufgabe.")
    duration_minutes: int = Field(..., gt=0, description="Dauer in Minuten.")
    fixed_start_time: datetime | None = None
    is_interruptible: bool = False
    priority: int = Field(3, ge=1, le=5)
    preferred_time_block: TimePreference | None = None
    required_location: str | None = None
    is_weather_dependent: bool = False
    # NEU: Das Verkehrsmittel für diesen Termin
    transportation_mode: TransportationMode | None = Field(None, description="Gewähltes Verkehrsmittel zum Erreichen des Ortes.")

class ScheduledSlot(BaseModel):
    event_id: str
    name: str
    start_time: datetime
    end_time: datetime

# =========================================================
# 3. API-REQUEST & RESPONSE-MODELLE
# =========================================================

class SchedulingRequest(BaseModel):
    user_id: str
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
# 4. ONBOARDING & NUTZERPROFIL-MODELLE
# =========================================================

class UserProfile(BaseModel):
    user_id: str
    occupation: str | None = Field(None, description="Beruf oder Studienfach.")
    hobbies: List[str] = Field([], description="Liste der Hobbys.")
    work_hours: str | None = Field(None, description="Typische Arbeitszeiten.")
    home_location: str = Field(..., description="Der Heimatort des Nutzers.")

class OnboardingRequest(BaseModel):
    user_id: str
    occupation: str | None
    hobbies: List[str]
    work_hours: str | None
    home_location: str
