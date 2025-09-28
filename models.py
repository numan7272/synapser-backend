from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum
from typing import List

# =========================================================
# 1. ENUMS (Feste Auswahlmöglichkeiten)
# =========================================================

class TaskType(str, Enum):
    """Klassifiziert das Ereignis, wichtig für Harte Constraints."""
    TASK = "flexible_task"          # Standard-Aufgabe (kann verschoben werden)
    APPOINTMENT = "fixed_appointment" # Fester Termin (muss eingehalten werden)
    DRIVING = "driving_time"        # Fahrtzeit (wird in Phase 3 genutzt)

class TimePreference(str, Enum):
    """Weiche Constraint: Bevorzugter Zeitblock für flexible Aufgaben."""
    MORNING = "morning"             # Vormittag (z.B. 8:00 - 12:00)
    AFTERNOON = "afternoon"           # Nachmittag (z.B. 12:00 - 17:00)
    EVENING = "evening"             # Abend (z.B. 17:00 - 22:00)

# =========================================================
# 2. KERN-DATENMODELLE
# =========================================================

class Event(BaseModel):
    """Definiert eine Aufgabe oder einen Termin und enthält alle Constraints."""
    id: str = Field(..., description="Eindeutige ID für das Ereignis.")
    name: str = Field(..., description="Kurze Beschreibung der Aufgabe.")
    type: TaskType = Field(..., description="Typ der Aufgabe (flexibel, fest, Fahrt).")
    duration_minutes: int = Field(..., gt=0, description="Erforderliche Dauer in Minuten.")
    fixed_start_time: datetime | None = None
    is_interruptible: bool = False
    priority: int = Field(3, ge=1, le=5)
    preferred_time_block: TimePreference | None = None
    required_location: str | None = None

class ScheduledSlot(BaseModel):
    """Definiert den vom KI-Planer zugewiesenen optimalen Zeitblock."""
    event_id: str
    name: str
    start_time: datetime
    end_time: datetime

# =========================================================
# 3. API-DATENMODELLE (HIER WAR DER FEHLER)
# =========================================================

class SchedulingRequest(BaseModel):
    """
    Definiert die Struktur der Anfrage an den /schedule/add-with-ai Endpunkt.
    Diese Klasse hat gefehlt.
    """
    current_events: List[Event]
    new_task_text: str

class SchedulingResponse(BaseModel):
    """Definiert die Struktur der finalen JSON-Antwort an das Frontend."""
    schedule: List[ScheduledSlot]
    explanation: str

