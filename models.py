# MODELS.PY (FEATURE 21 UPDATE)
# Die Event-Klasse wurde um das neue Feld 'is_weather_dependent' erweitert.

from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum
from typing import List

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

# =========================================================
# 2. DATENMODELL: Event
# =========================================================

class Event(BaseModel):
    id: str = Field(..., description="Eindeutige ID für das Ereignis.")
    name: str = Field(..., description="Kurze Beschreibung der Aufgabe.")
    
    # Harte Constraints
    type: TaskType = Field(..., description="Typ der Aufgabe (flexibel, fest, Fahrt).")
    duration_minutes: int = Field(..., gt=0, description="Erforderliche Dauer in Minuten.")
    fixed_start_time: datetime | None = Field(None, description="Für APPOINTMENT: Exakte Startzeit.")
    is_interruptible: bool = Field(False, description="Darf die Aufgabe unterbrochen werden?")
    
    # Weiche Constraints
    priority: int = Field(3, ge=1, le=5, description="Priorität (1=Höchste, 5=Niedrigste).")
    preferred_time_block: TimePreference | None = Field(None, description="Bevorzugte Tageszeit.")
    
    # Geo- & Wetter-Constraints (Phase 3)
    required_location: str | None = Field(None, description="Erforderlicher Standort für die Aufgabe.")
    
    # NEU (FEATURE 21): Wetterabhängigkeit
    is_weather_dependent: bool = Field(
        False, description="Ist die Aufgabe vom Wetter abhängig (z.B. Outdoor-Aktivität)?"
    )

# =========================================================
# 3. API-SPEZIFISCHE MODELLE
# =========================================================

class ScheduledSlot(BaseModel):
    event_id: str
    name: str
    start_time: datetime
    end_time: datetime

class SchedulingRequest(BaseModel):
    """Das Modell für den Body der /add-with-ai Anfrage."""
    current_events: List[Event]
    new_task_text: str

class SchedulingResponse(BaseModel):
    """Das einheitliche Antwortmodell für alle Endpunkte."""
    schedule: List[ScheduledSlot]
    explanation: str

