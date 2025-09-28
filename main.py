from fastapi import FastAPI, HTTPException
from models import Event, ScheduledSlot, SchedulingResponse
from scheduler import generate_optimized_schedule
from llm_interface import parse_task_with_gemini, generate_schedule_explanation
import uvicorn
from typing import List
from datetime import date

# --- Datenmodell für KI-Anfrage ---
from pydantic import BaseModel
class AiTaskRequest(BaseModel):
    current_events: List[Event]
    new_task_text: str

# =========================================================
# APP INITIALISIERUNG
# =========================================================
app = FastAPI(
    title="Synapser Scheduling API",
    description="API zur intelligenten Optimierung von Tagesplänen mit Constraint Solving und KI."
)

# =========================================================
# API ENDPUNKTE
# =========================================================

@app.post(
    "/schedule/optimize", 
    response_model=SchedulingResponse,
    summary="Optimiert einen Tagesplan (MVP-Endpunkt)"
)
async def optimize_schedule(events: List[Event]):
    if not events:
        return SchedulingResponse(schedule=[], explanation="Dein Tag ist noch leer! Füge Aufgaben hinzu, um ihn zu planen.")

    optimized_slots = generate_optimized_schedule(events)

    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")
    
    # NEU: Erklärung generieren lassen
    explanation = generate_schedule_explanation(optimized_slots)
    
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post(
    "/schedule/add-with-ai", 
    response_model=SchedulingResponse,
    summary="Fügt eine Aufgabe mittels KI hinzu und plant den Tag neu"
)
async def add_schedule_with_ai(request: AiTaskRequest):
    """
    Empfängt einen bestehenden Plan und eine neue Aufgabe in Textform.
    Nutzt Gemini, um den Text in ein Event-Objekt umzuwandeln.
    Fügt das neue Event zur Liste hinzu.
    Übergibt die komplette Liste an den Solver zur Neuplanung.
    """
    reference_date = date.today()
    if request.current_events:
        # Bestimmt das Datum aus dem ersten Event mit einer festen Zeit, ansonsten wird heute genommen
        first_fixed_event = next((e for e in request.current_events if e.fixed_start_time), None)
        if first_fixed_event:
            reference_date = first_fixed_event.fixed_start_time.date()
    
    new_event = parse_task_with_gemini(request.new_task_text, reference_date)
    
    if new_event is None:
        raise HTTPException(status_code=400, detail="Die KI konnte die Aufgabe nicht verstehen oder verarbeiten. Bitte formulieren Sie die Anfrage klarer.")

    all_events = request.current_events + [new_event]
    optimized_slots = generate_optimized_schedule(all_events)

    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich nach Hinzufügen der neuen Aufgabe.")

    # NEU: Erklärung generieren lassen
    explanation = generate_schedule_explanation(optimized_slots)

    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

# =========================================================
# LOKALER STARTPUNKT
# =========================================================
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)