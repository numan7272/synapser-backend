from fastapi import FastAPI
from models import Event, ScheduledSlot # Import der Pydantic-Datenmodelle
from scheduler import generate_optimized_schedule # Import des KI-Kerns (Feature 02)
import uvicorn
from typing import List

# =========================================================
# APP INITIALISIERUNG
# =========================================================

# FastAPI-App initialisieren. Der Titel wird in der Swagger UI angezeigt.
app = FastAPI(title="Synapser Scheduling API")

# =========================================================
# API ENDPUNKT DEFINITION
# =========================================================

@app.post(
    "/schedule/optimize", 
    response_model=List, 
    summary="Optimiert einen Tagesplan basierend auf KI-Constraints"
)
async def optimize_schedule(events: List[Event]):
    """
    Empfängt eine Liste von Events (Aufgaben, Termine, Constraints) vom Frontend 
    und übergibt diese an den Constraint-Solver (OR-Tools).[1, 2]
    
    Der Solver berechnet den optimalen Stundenplan unter Berücksichtigung aller 
    Prioritäten, festen Zeiten und geschätzten Dauern.
    """
    
    # Aufruf des Constraint Programming Kerns aus scheduler.py
    optimized_slots = generate_optimized_schedule(events)
    
    # Rückgabe der Liste der optimal zugewiesenen Zeitblöcke an das Frontend
    return optimized_slots

# =========================================================
# LOKALER STARTPUNKT
# =========================================================

if __name__ == "__main__":
    # Startet den Uvicorn-Server für lokale Entwicklung und Debugging in VS Code.
    # --reload ermöglicht das automatische Neuladen bei Code-Änderungen.
    uvicorn.run(app, host="0.0.0.0", port=8000)