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
# 2. EINGABEKLASSE: Event
# =========================================================


class Event(BaseModel):
    id: str = Field(..., description="Eindeutige ID für das Ereignis.")
    name: str = Field(..., description="Kurze Beschreibung der Aufgabe.")
    type: TaskType = Field(..., description="Typ der Aufgabe (flexibel, fest, Fahrt).")
    duration_minutes: int = Field(
        ..., gt=0, description="Erforderliche Dauer in Minuten."
    )
    fixed_start_time: datetime | None = Field(
        None, description="Für APPOINTMENT: Exakte Startzeit."
    )
    is_interruptible: bool = Field(
        False, description="Darf die Aufgabe unterbrochen werden?"
    )
    priority: int = Field(3, ge=1, le=5, description="Priorität (1=Höchste).")
    preferred_time_block: TimePreference | None = Field(
        None, description="Bevorzugte Tageszeit."
    )
    required_location: str | None = Field(None, description="Erforderlicher Standort.")
    is_weather_dependent: bool = Field(
        False, description="Ist die Aufgabe wetterabhängig?"
    )


# =========================================================
# 3. AUSGABEKLASSEN
# =========================================================


class ScheduledSlot(BaseModel):
    event_id: str
    name: str
    start_time: datetime
    end_time: datetime


class SchedulingResponse(BaseModel):
    schedule: List[ScheduledSlot]
    explanation: str


# =========================================================
# 4. ANFRAGEKLASSE FÜR KI-ENDPUNKT
# =========================================================
class SchedulingRequest(BaseModel):
    current_events: List[Event] = Field(
        [], description="Liste der bereits existierenden Events für den Tag."
    )
    new_task_text: str = Field(
        ..., description="Die neue Aufgabe in natürlicher Sprache."
    )


# =========================================================
# 5. NEU (FEATURE 24): MODELLE FÜR AUTOMATION
# =========================================================


class SleepTimeResponse(BaseModel):
    """
    Definiert die Antwortstruktur für die Schlafenszeit-Automation.
    """

    first_event_name: str = Field(
        ..., description="Name des ersten Termins am nächsten Tag."
    )
    first_event_start_time: datetime = Field(
        ..., description="Startzeit des ersten Termins."
    )
    recommended_sleep_time: datetime = Field(
        ..., description="Empfohlene Schlafenszeit am Vorabend."
    )
    required_sleep_duration_hours: float = Field(
        ...,
        description="Anzahl der Stunden Schlaf, die für diesen Plan empfohlen werden.",
    )
