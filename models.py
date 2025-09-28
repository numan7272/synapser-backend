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
    DRIVING = "driving_time"        # Fahrtzeit (wird später in Phase 3 genutzt)

class TimePreference(str, Enum):
    """Weiche Constraint: Bevorzugter Zeitblock für flexible Aufgaben."""
    MORNING = "morning"             # Vormittag (z.B. 8:00 - 12:00)
    AFTERNOON = "afternoon"           # Nachmittag (z.B. 12:00 - 17:00)
    EVENING = "evening"             # Abend (z.B. 17:00 - 22:00)

# =========================================================
# 2. EINGABEKLASSE: Event (Die Constraints für den Solver)
# =========================================================

class Event(BaseModel):
    """
    Definiert eine Aufgabe oder einen Termin und enthält alle Constraints.
    Wird vom Frontend an den API-Endpunkt gesendet.
    """
    id: str = Field(..., description="Eindeutige ID für das Ereignis.")
    name: str = Field(..., description="Kurze Beschreibung der Aufgabe.")
    
    # HARD CONSTRAINTS (Müssen vom Solver erfüllt werden)
    type: TaskType = Field(..., description="Typ der Aufgabe (flexibel, fest, Fahrt).")
    duration_minutes: int = Field(..., gt=0, description="Erforderliche Dauer in Minuten.")
    
    fixed_start_time: datetime | None = Field(
        None, description="Für APPOINTMENT: Exakte, unverschiebbare Startzeit."
    )
    is_interruptible: bool = Field(
        False, description="Darf der Solver die Aufgabe in mehrere Zeitblöcke aufteilen?"
    )
    
    # SOFT CONSTRAINTS (Sollten vom Solver optimiert werden) [2]
    priority: int = Field(
        3, ge=1, le=5, description="Priorität der Aufgabe (1 = Höchste, 5 = Niedrigste)."
    )
    preferred_time_block: TimePreference | None = Field(
        None, description="Bevorzugte Tageszeit für die Platzierung."
    )
    
    # Zukünftiger Constraint für Phase 3: Geo-Daten
    required_location: str | None = Field(
        None, description="Erforderlicher Standort für die Aufgabe (z.B. 'Büro', 'Supermarkt')."
    )

# =========================================================
# 3. AUSGABEKLASSE: ScheduledSlot (Das Ergebnis des Solvers)
# =========================================================

class ScheduledSlot(BaseModel):
    """
    Definiert den vom KI-Planer zugewiesenen optimalen Zeitblock.
    """
    event_id: str
    name: str
    start_time: datetime = Field(..., description="Vom Solver berechnete Startzeit.")
    end_time: datetime = Field(..., description="Vom Solver berechnete Endzeit.")

# =========================================================
# 4. NEUE AUSGABEKLASSE: SchedulingResponse (Kombinierte Antwort)
# =========================================================

class SchedulingResponse(BaseModel):
    """
    Definiert die finale Antwortstruktur der API, die den Plan und die Erklärung enthält.
    """
    schedule: List[ScheduledSlot] = Field(..., description="Die Liste der geplanten Zeitblöcke.")
    explanation: str = Field(..., description="Eine von der KI generierte Erklärung des Plans.")
