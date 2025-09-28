from fastapi import FastAPI, HTTPException
from models import Event, ScheduledSlot # Import der Pydantic-Datenmodelle
from scheduler import generate_optimized_schedule # Import des KI-Kerns
from llm_interface import parse_task_with_gemini # NEU: Import des Gemini-Interfaces
import uvicorn
from typing import List
from datetime import datetime
from pydantic import BaseModel

# =========================================================
# APP INITIALISIERUNG
# =========================================================
app = FastAPI(
    title="Synapser Scheduling API",
    description="API zur intelligenten Optimierung von Tagesplänen mit Constraint Solving und KI."
)

# =========================================================
# NEUES DATENMODELL FÜR DIE KI-ANFRAGE
# =========================================================
class AIUpdateRequest(BaseModel):
    current_events: List[Event]
    new_task_text: str

# =========================================================
# API ENDPUNKTE
# =========================================================

@app.post(
    "/schedule/optimize", 
    response_model=List[ScheduledSlot],
    summary="Optimiert einen Tagesplan (MVP-Endpunkt)"
)
async def optimize_schedule(events: List[Event]):
    """Empfängt eine Liste von Events und berechnet den optimalen Plan."""
    if not events:
        return []
    optimized_slots = generate_optimized_schedule(events)
    if optimized_slots is None:
        raise HTTPException(
            status_code=409,
            detail="Keine gültige Planung möglich. Die Termine und Aufgaben stehen im Konflikt."
        )
    return optimized_slots

# --- NEUER ENDPUNKT FÜR PHASE 2 ---
@app.post(
    "/schedule/add-with-ai",
    response_model=List[ScheduledSlot],
    summary="Fügt eine Aufgabe mittels KI hinzu und plant den Tag neu"
)
async def add_task_with_ai(request: AIUpdateRequest):
    """
    Empfängt einen bestehenden Plan und eine neue Aufgabe in Textform.
    1. Nutzt Gemini, um den Text in ein Event-Objekt umzuwandeln.
    2. Fügt das neue Event zur Liste hinzu.
    3. Übergibt die komplette Liste an den Solver zur Neuplanung.
    """
    # Das heutige Datum als Referenz für Gemini (z.B. für "morgen")
    today = datetime.now().date()
    
    # Rufe die neue LLM-Schnittstelle auf
    new_event = parse_task_with_gemini(request.new_task_text, today)
    
    if not new_event:
        raise HTTPException(
            status_code=400, # Bad Request
            detail="Die KI konnte die Aufgabe nicht verstehen oder verarbeiten. Bitte formulieren Sie die Anfrage klarer."
        )
        
    # Füge das neue, von der KI erstellte Event zur bestehenden Liste hinzu
    all_events = request.current_events + [new_event]
    
    # Rufe den bekannten Solver mit der aktualisierten Event-Liste auf
    optimized_slots = generate_optimized_schedule(all_events)
    
    if optimized_slots is None:
        raise HTTPException(
            status_code=409, # Conflict
            detail="Keine gültige Planung möglich, nachdem die neue Aufgabe hinzugefügt wurde. Die Termine stehen im Konflikt."
        )
        
    return optimized_slots


# =========================================================
# LOKALER STARTPUNKT
# =========================================================
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
