# MAIN API - UPDATE FÜR FEATURE 25
# Der /add-with-ai Endpunkt wurde angepasst, um eine LISTE von neuen
# Events zu verarbeiten, anstatt nur einem.

from fastapi import FastAPI, HTTPException
from models import Event, SchedulingRequest, SchedulingResponse
from scheduler import generate_optimized_schedule
from llm_interface import parse_task_with_gemini, generate_schedule_explanation
import uvicorn
from typing import List

app = FastAPI(
    title="Synapser Scheduling API",
    description="API zur intelligenten Optimierung von Tagesplänen mit Constraint Solving und KI."
)

# =========================================================
# API ENDPUNKTE
# =========================================================

@app.post("/schedule/optimize", response_model=SchedulingResponse)
async def optimize_schedule(events: List[Event]):
    if not events:
        return SchedulingResponse(schedule=[], explanation="Der Plan ist leer.")

    optimized_slots = generate_optimized_schedule(events)
    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")

    explanation = await generate_schedule_explanation(optimized_slots)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

@app.post("/schedule/add-with-ai", response_model=SchedulingResponse)
async def add_with_ai(data: SchedulingRequest):
    """
    Empfängt einen bestehenden Plan und eine neue Aufgabe in Textform.
    Nutzt Gemini, um den Text in eine LISTE von Event-Objekten umzuwandeln.
    Fügt die neuen Events zur Liste hinzu und plant neu.
    """
    # Schritt 1: Die KI analysiert den Text und gibt eine LISTE von Events zurück
    new_events = await parse_task_with_gemini(data.new_task_text)
    
    if not new_events:
        raise HTTPException(status_code=400, detail="Die KI konnte die Aufgabe nicht verstehen oder verarbeiten. Bitte formulieren Sie die Anfrage klarer.")
    
    # Schritt 2: Kombiniere die bestehenden und die neuen Events
    all_events = data.current_events + new_events
    
    # Schritt 3: Der Solver plant den kombinierten Tag neu
    optimized_slots = generate_optimized_schedule(all_events)
    if optimized_slots is None:
        raise HTTPException(status_code=409, detail="Keine gültige Planung möglich.")
    
    # Schritt 4: Die KI generiert eine Erklärung für den neuen Plan
    explanation = await generate_schedule_explanation(optimized_slots, data.new_task_text)
    return SchedulingResponse(schedule=optimized_slots, explanation=explanation)

# =========================================================
# LOKALER STARTPUNKT
# =========================================================
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

