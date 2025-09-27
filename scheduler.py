from ortools.sat.python import cp_model
from datetime import datetime, timedelta
from models import Event, ScheduledSlot, TaskType, TimePreference 
from typing import List, Dict, Any

# Definiert den Zeitrahmen des Tages in Minuten
DAY_START_MINUTE = 0  # 00:00 Uhr
DAY_END_MINUTE = 24 * 60 - 1  # 23:59 Uhr (1439 Minuten)

def generate_optimized_schedule(events: List[Event]) -> List:
    """
    Erstellt ein OR-Tools Constraint Programming Modell, implementiert Harte 
    Constraints und generiert einen zulässigen (feasiblen) Zeitplan.
    """
    
    # ----------------------------------------------------
    # 1. INITIALISIERUNG DES MODELLS UND DER VARIABLEN-LISTEN
    # ----------------------------------------------------
    model = cp_model.CpModel()
    intervals =          # Liste zur Speicherung aller Intervall-Variablen
    event_variables = {}    # Dictionary zur Speicherung der CSP-Variablen pro Event-ID

    # Schleife zur Erstellung der Variablen für jedes Ereignis
    for event in events:
        
        # Startzeit-Variable (Kann überall im Tagesrahmen liegen)
        start = model.NewIntVar(
            DAY_START_MINUTE, 
            DAY_END_MINUTE, 
            f'start_{event.id}'
        )
        
        # Endzeit-Variable (Kann überall im Tagesrahmen liegen)
        end = model.NewIntVar(
            DAY_START_MINUTE, 
            DAY_END_MINUTE, 
            f'end_{event.id}'
        )
        
        duration = event.duration_minutes
        
        # Intervall-Variable: Repräsentiert die Aufgabe in der Zeit
        interval = model.NewIntervalVar(
            start, 
            duration, 
            end, 
            f'interval_{event.id}'
        )
        intervals.append(interval)

        # Speichert die Variablen für die Extraktion und spätere Constraints (Feature 04)
        event_variables[event.id] = {
            'event': event, 
            'start_var': start, 
            'end_var': end, 
            'duration': duration,
            'interval_var': interval
        }
        
        # -------------------------------------------------------------------
        # B. HARTE CONSTRAINTS, DIE INNERHALB DER SCHLEIFE DEFINIERT WERDEN
        # -------------------------------------------------------------------
        
        # HARD CONSTRAINT 1: Einhaltung fester Termine (z.B. Schulzeit, Arztbesuch)
        if event.type == TaskType.APPOINTMENT and event.fixed_start_time:
            
            # Konvertiere die feste datetime-Startzeit in Minuten seit Mitternacht
            fixed_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
            
            # Erzwungene Startzeit: MUSS dem festen Zeitpunkt entsprechen.
            model.Add(start == fixed_minute)
            
            # Erzwungene Endzeit: MUSS Start + Dauer entsprechen.
            model.Add(end == fixed_minute + duration)
            
        # HARD CONSTRAINT 2: Dauer muss eingehalten werden
        # Die Differenz zwischen Ende und Start muss exakt der Dauer entsprechen.
        model.Add(end - start == duration)


    # -------------------------------------------------------------------
    # C. HARTE CONSTRAINTS, DIE NACH DER SCHLEIFE DEFINIERT WERDEN
    # -------------------------------------------------------------------

    # HARD CONSTRAINT 3: Keine Überlappung aller Aufgaben
    # Stellt sicher, dass sich keines der Zeitfenster überschneidet. [1, 2]
    if intervals:
        model.AddNoOverlap(intervals) 
        
    # ----------------------------------------------------
    # 2. ZIELFUNKTION DEFINIEREN (Wird in Feature 04 implementiert)
    # ----------------------------------------------------
    
    # model.Minimize(sum(objective_terms))

    # ----------------------------------------------------
    # 3. SOLVER AUSFÜHREN UND ERGEBNISSE EXTRAHIEREN
    # ----------------------------------------------------
    
    solver = cp_model.CpSolver()
    # Konfiguriere den Solver für die Suche nach einer Lösung (Optimierung folgt in Feature 04)
    status = solver.Solve(model)
    
    results =
    
    # Überprüfen, ob eine zulässige (feasibler) oder optimale Lösung gefunden wurde
    if status == cp_model.OPTIMAL or status == cp_model.FEASIBLE:
        
        for event_id, vars in event_variables.items():
            
            # Liest den vom Solver berechneten Start- und Endwert in Minuten aus.
            start_minute = solver.Value(vars['start_var'])
            end_minute = solver.Value(vars['end_var'])
            
            # Konvertierung der Minuten zurück in datetime-Objekte (Basis: 00:00)
            base_datetime = datetime.min.replace(hour=0, minute=0)
            start_time = base_datetime + timedelta(minutes=start_minute)
            end_time = base_datetime + timedelta(minutes=end_minute)

            results.append(ScheduledSlot(
                event_id=event_id,
                name=vars['event'].name,
                start_time=start_time,
                end_time=end_time
            ))
            
    # HIER: Zukünftige Fehlerbehandlung für status == INFEASIBLE (Plan unmöglich) hinzufügen.

    return results
