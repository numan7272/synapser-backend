# scheduler.py
from ortools.sat.python import cp_model
from datetime import datetime, timedelta
from models import Event, ScheduledSlot, TaskType # models.py enthält Event und ScheduledSlot

# Definiert den Zeitrahmen des Tages in Minuten (0 bis 1440)
# Start des Zeitfensters (00:00)
DAY_START_MINUTE = 0 
# Ende des Zeitfensters (23:59)
DAY_END_MINUTE = 24 * 60 - 1 

# Konstante für die Zeiteinheit
MINUTE_INTERVAL = 1

# Dictionary zur Speicherung der Variablen für die spätere Extraktion
event_variables = {}

def generate_optimized_schedule(events: list[Event]) -> list:
    """
    Erstellt ein OR-Tools Constraint Programming Modell und definiert die
    Variablen für jede Aufgabe.
    """
    model = cp_model.CpModel()
    
    # Liste für die Intervall-Variablen (wichtig für den NoOverlap-Constraint in Feature 03)
    intervals = 

    # ----- 1. DEFINITION DER VARIABLEN FÜR JEDES EVENT -----
    for event in events:
        
        # Startzeit-Variable: Kann zwischen DAY_START und DAY_END liegen.
        start = model.NewIntVar(
            DAY_START_MINUTE, 
            DAY_END_MINUTE, 
            f'start_{event.id}'
        )
        
        # Endzeit-Variable: Kann zwischen DAY_START und DAY_END liegen.
        # Wichtig: Die Endzeit muss größer oder gleich der Startzeit sein.
        end = model.NewIntVar(
            DAY_START_MINUTE, 
            DAY_END_MINUTE, 
            f'end_{event.id}'
        )
        
        # Dauer-Variable (konstant in Phase 1)
        duration = event.duration_minutes
        
        # Intervall-Variable: Repräsentiert die Aufgabe in der Zeit
        interval = model.NewIntervalVar(
            start, 
            duration, 
            end, 
            f'interval_{event.id}'
        )
        intervals.append(interval)

        # Speichert die Variablen für die spätere Nutzung (Extraktion und Constraints)
        event_variables[event.id] = {
            'event': event, 
            'start_var': start, 
            'end_var': end, 
            'interval_var': interval
        }

    # In Feature 03 werden hier die model.Add() Constraints hinzugefügt
    # In Feature 04 wird hier model.Minimize() definiert

    # ----- 2. SOLVER AUSFÜHREN UND ERGEBNISSE EXTRAHIEREN (Prototyp) -----
    solver = cp_model.CpSolver()
    
    # Stellen Sie sicher, dass wir eine Lösung finden können
    status = solver.Solve(model)
    
    results = 
    
    if status == cp_model.OPTIMAL or status == cp_model.FEASIBLE:
        # **WICHTIG:** In Feature 02 können wir die Ergebnisse noch nicht korrekt extrahieren, 
        # da die Hard Constraints (Feature 03) fehlen.
        # Wir geben jedoch die grundlegenden Strukturvariablen zurück:
        
        for event_id, vars in event_variables.items():
            # Da keine Optimierung stattfindet, sind die Werte nur die Grenzen.
            # Nach Feature 03/04 werden hier die tatsächlichen gelösten Werte abgefragt:
            # start_minute = solver.Value(vars['start_var'])
            
            # Platzhalter-Konvertierung (wird in Feature 03 korrigiert)
            start_time_placeholder = datetime.min + timedelta(minutes=DAY_START_MINUTE)
            
            results.append(ScheduledSlot(
                event_id=event_id,
                name=vars['event'].name,
                start_time=start_time_placeholder,
                end_time=start_time_placeholder + timedelta(minutes=vars['event'].duration_minutes)
            ))

    return results