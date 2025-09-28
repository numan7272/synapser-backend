from ortools.sat.python import cp_model
from datetime import datetime, timedelta
from typing import List
from models import Event, ScheduledSlot, TaskType, TimePreference

# Definiert den Zeitrahmen des Tages in Minuten ab Mitternacht
DAY_START_MINUTE = 0      # 00:00 Uhr
DAY_END_MINUTE = 24 * 60  # Bis 24:00 Uhr

# NEU: Ein harter Rahmen für alle flexiblen Aufgaben
PLAN_START_MINUTE = 8 * 60  # Planbare Zeit beginnt um 08:00 Uhr
PLAN_END_MINUTE = 22 * 60   # Planbare Zeit endet um 22:00 Uhr

# Definiert die Zeitblöcke in Minuten für die Soft Constraints
TIME_BLOCKS_MINUTES = {
    TimePreference.MORNING: (8 * 60, 12 * 60),
    TimePreference.AFTERNOON: (12 * 60, 17 * 60),
    TimePreference.EVENING: (17 * 60, 22 * 60),
}

# Gewichtung der "Strafpunkte" für die Zielfunktion
PENALTY_TIME_PREFERENCE = 1000 
PENALTY_PRIORITY_WEIGHT = 200 


def generate_optimized_schedule(events: List[Event]) -> List[ScheduledSlot] | None:
    """
    Erstellt ein OR-Tools Constraint Programming Modell, implementiert Harte 
    und Weiche Constraints und generiert einen optimalen Zeitplan.
    Diese Version enthält einen festen Tagesrahmen für flexible Aufgaben.
    """
    
    plan_date = datetime.now()
    for event in events:
        if event.fixed_start_time:
            plan_date = event.fixed_start_time
            break
    plan_start_dt = plan_date.replace(hour=0, minute=0, second=0, microsecond=0)

    model = cp_model.CpModel()
    event_variables = {}
    intervals = []
    objective_terms = []

    for event in events:
        start_var = model.NewIntVar(DAY_START_MINUTE, DAY_END_MINUTE, f'start_{event.id}')
        end_var = model.NewIntVar(DAY_START_MINUTE, DAY_END_MINUTE, f'end_{event.id}')
        duration = event.duration_minutes
        interval_var = model.NewIntervalVar(start_var, duration, end_var, f'interval_{event.id}')
        
        intervals.append(interval_var)
        event_variables[event.id] = {'event': event, 'start_var': start_var, 'end_var': end_var}
        
        # --- HARTE CONSTRAINTS ---
        # 1. Feste Termine exakt einhalten
        if event.type == TaskType.APPOINTMENT and event.fixed_start_time:
            fixed_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
            model.Add(start_var == fixed_minute)
        
        # 2. KORREKTUR 3: Flexible Aufgaben nur in der "wachen" Zeit planen
        if event.type == TaskType.TASK:
            model.Add(start_var >= PLAN_START_MINUTE)
            model.Add(end_var <= PLAN_END_MINUTE)
            
    # 3. Keine Überlappung aller Aufgaben
    model.AddNoOverlap(intervals)

    # --- WEICHE CONSTRAINTS (OPTIMIERUNGSZIEL) ---
    for event_id, variables in event_variables.items():
        event = variables['event']
        start_var = variables['start_var']
        
        priority_weight = (6 - event.priority) 
        objective_terms.append(start_var * priority_weight)

        if event.preferred_time_block:
            pref_start, pref_end = TIME_BLOCKS_MINUTES[event.preferred_time_block]
            
            is_outside_preference = model.NewBoolVar(f'outside_pref_{event.id}')
            # Ein Task ist außerhalb, wenn er VOR dem Block startet ODER NACH dem Block endet
            model.Add(start_var < pref_start).OnlyEnforceIf(is_outside_preference)
            model.Add(start_var + event.duration_minutes > pref_end).OnlyEnforceIf(is_outside_preference)
            
            objective_terms.append(is_outside_preference * PENALTY_TIME_PREFERENCE)

    model.Minimize(sum(objective_terms))

    # --- LÖSUNG FINDEN UND ZURÜCKGEBEN ---
    solver = cp_model.CpSolver()
    status = solver.Solve(model)
    
    if status == cp_model.OPTIMAL or status == cp_model.FEASIBLE:
        results = []
        for event_id, variables in event_variables.items():
            start_minute = solver.Value(variables['start_var'])
            end_minute = start_minute + variables['event'].duration_minutes
            
            start_time = plan_start_dt + timedelta(minutes=start_minute)
            end_time = plan_start_dt + timedelta(minutes=end_minute)

            results.append(ScheduledSlot(
                event_id=event_id,
                name=variables['event'].name,
                start_time=start_time,
                end_time=end_time
            ))
        
        results.sort(key=lambda x: x.start_time)
        return results
    else:
        return None

