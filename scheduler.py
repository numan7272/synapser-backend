# HYBRID SCHEDULER (FEATURE 21 - KOMPLETT)
# Diese Version enthält den vollständigen Code für BEIDE Algorithmen.

from ortools.sat.python import cp_model
from datetime import datetime, timedelta, time
from models import Event, ScheduledSlot, TaskType, TimePreference
from typing import List, Dict
from geo_service import get_travel_time_minutes
from weather_service import is_bad_weather_forecasted
import uuid

# =========================================================
# 0. KONSTANTEN
# =========================================================
DAY_START_MINUTE = 0
DAY_END_MINUTE = 24 * 60 - 1
WORK_DAY_START_MINUTE = 8 * 60
WORK_DAY_END_MINUTE = 22 * 60
TIME_PREFERENCE_WINDOWS = {
    TimePreference.MORNING: (8 * 60, 12 * 60),
    TimePreference.AFTERNOON: (12 * 60, 17 * 60),
    TimePreference.EVENING: (17 * 60, 22 * 60),
}

# =========================================================
# 1. HAUPTFUNKTION (DIE "WEICHE")
# =========================================================

def generate_optimized_schedule(events: List[Event], home_location: str = "Kiel, Deutschland") -> List[ScheduledSlot] | None:
    """
    Dispatcher-Funktion, die den passenden Algorithmus auswählt und den Wetter-Check durchführt.
    """
    if not events:
        return []

    # --- Wetter-Check (Feature 21) ---
    filtered_events = []
    tomorrow = datetime.now().date() + timedelta(days=1)
    for event in events:
        if event.is_weather_dependent and event.required_location:
            if is_bad_weather_forecasted(event.required_location, tomorrow):
                print(f"WARNUNG: Wetterabhängige Aufgabe '{event.name}' wird wegen schlechter Vorhersage übersprungen.")
                continue  # Überspringe dieses Event
        filtered_events.append(event)
    
    num_events = len(filtered_events)
    print(f"INFO: Hybrid-Scheduler startet mit {num_events} Aufgaben nach Wetter-Check.")

    if num_events == 0:
        return []

    # Tier 1: Hochpräziser Solver
    if num_events < 15:
        print("INFO: Nutze Tier 1: CP-SAT Solver.")
        return _solve_with_cp_sat(filtered_events, home_location)

    # Tier 2: Schneller Greedy-Algorithmus
    else:
        print("INFO: Nutze Tier 2: Schneller Greedy-Algorithmus.")
        return _solve_with_greedy_algorithm(filtered_events, home_location)


# =========================================================
# 2. TIER 1: CP-SAT SOLVER (HOCHPRÄZISE)
# =========================================================

def _solve_with_cp_sat(events: List[Event], home_location: str) -> List[ScheduledSlot] | None:
    """
    Der originale, hochpräzise Constraint Programming Solver.
    """
    model = cp_model.CpModel()
    
    # Events mit Fahrten anreichern
    all_events_with_drives = []
    drive_to_event_map, drive_from_event_map = {}, {}
    for event in events:
        all_events_with_drives.append(event)
        if event.required_location and event.required_location.lower() != home_location.lower():
            travel_to_minutes = get_travel_time_minutes(home_location, event.required_location)
            if travel_to_minutes:
                drive_to = Event(id=f"drive_to_{event.id}", name=f"Fahrt zu: {event.name}", type=TaskType.DRIVING, duration_minutes=travel_to_minutes, priority=1)
                all_events_with_drives.append(drive_to)
                drive_to_event_map[drive_to.id] = event.id
            travel_from_minutes = get_travel_time_minutes(event.required_location, home_location)
            if travel_from_minutes:
                drive_from = Event(id=f"drive_from_{event.id}", name=f"Rückfahrt von: {event.name}", type=TaskType.DRIVING, duration_minutes=travel_from_minutes, priority=1)
                all_events_with_drives.append(drive_from)
                drive_from_event_map[drive_from.id] = event.id

    # Solver-Variablen erstellen
    event_variables = {}
    intervals = []
    for event in all_events_with_drives:
        start = model.NewIntVar(DAY_START_MINUTE, DAY_END_MINUTE, f'start_{event.id}')
        end = model.NewIntVar(DAY_START_MINUTE, DAY_END_MINUTE, f'end_{event.id}')
        interval = model.NewIntervalVar(start, event.duration_minutes, end, f'interval_{event.id}')
        intervals.append(interval)
        event_variables[event.id] = {'event': event, 'start_var': start, 'end_var': end, 'interval_var': interval}
        
    # Harte Constraints
    model.AddNoOverlap(intervals)
    for event_id, variables in event_variables.items():
        event = variables['event']
        start_var, end_var = variables['start_var'], variables['end_var']
        if event.type == TaskType.APPOINTMENT and event.fixed_start_time:
            fixed_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
            model.Add(start_var == fixed_minute)
        if event.type in [TaskType.TASK, TaskType.DRIVING]:
            model.Add(start_var >= WORK_DAY_START_MINUTE)
            model.Add(end_var <= WORK_DAY_END_MINUTE)
    
    for drive_to_id, main_event_id in drive_to_event_map.items():
        model.Add(event_variables[drive_to_id]['end_var'] == event_variables[main_event_id]['start_var'])
    for drive_from_id, main_event_id in drive_from_event_map.items():
        model.Add(event_variables[drive_from_id]['start_var'] == event_variables[main_event_id]['end_var'])

    # Weiche Constraints (Zielfunktion)
    objective_terms = []
    for event_id, variables in event_variables.items():
        event, start_var = variables['event'], variables['start_var']
        priority_weight = (6 - event.priority)
        objective_terms.append(start_var * priority_weight)
        if event.preferred_time_block and event.preferred_time_block in TIME_PREFERENCE_WINDOWS:
            pref_start, pref_end = TIME_PREFERENCE_WINDOWS[event.preferred_time_block]
            is_outside = model.NewBoolVar(f'outside_{event_id}')
            model.Add(start_var < pref_start).OnlyEnforceIf(is_outside)
            model.Add(start_var > pref_end).OnlyEnforceIf(is_outside) # Simple logic for outside window
            objective_terms.append(is_outside * 1000)
    model.Minimize(sum(objective_terms))

    # Solver laufen lassen
    solver = cp_model.CpSolver()
    status = solver.Solve(model)
    
    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        results = []
        base_date = next((e.fixed_start_time.date() for e in events if e.fixed_start_time), datetime.now().date() + timedelta(days=1))
        for event_id, variables in event_variables.items():
            start_minute = solver.Value(variables['start_var'])
            end_minute = start_minute + variables['event'].duration_minutes
            start_time = datetime.combine(base_date, time()) + timedelta(minutes=start_minute)
            end_time = datetime.combine(base_date, time()) + timedelta(minutes=end_minute)
            results.append(ScheduledSlot(event_id=event_id, name=variables['event'].name, start_time=start_time, end_time=end_time))
        results.sort(key=lambda x: x.start_time)
        return results
    return None

# =========================================================
# 3. TIER 2: GREEDY-ALGORITHMUS (SCHNELL)
# =========================================================

def _solve_with_greedy_algorithm(events: List[Event], home_location: str) -> List[ScheduledSlot] | None:
    """
    Ein schneller "gieriger" Algorithmus, der Aufgaben priorisiert und sequenziell platziert.
    """
    schedule: Dict[int, str] = {i: "free" for i in range(DAY_START_MINUTE, DAY_END_MINUTE + 1)}
    
    # Feste Termine zuerst eintragen
    fixed_events = [e for e in events if e.type == TaskType.APPOINTMENT and e.fixed_start_time]
    flexible_events = [e for e in events if e.type != TaskType.APPOINTMENT]
    
    base_date = next((e.fixed_start_time.date() for e in fixed_events if e.fixed_start_time), datetime.now().date() + timedelta(days=1))
    results = []

    for event in fixed_events:
        start_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
        for i in range(event.duration_minutes):
            schedule[start_minute + i] = event.id
        start_time = datetime.combine(base_date, event.fixed_start_time.time())
        end_time = start_time + timedelta(minutes=event.duration_minutes)
        results.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=start_time, end_time=end_time))
        
    # Flexible Events sortieren: Prio 1-2, dann nach Dauer
    flexible_events.sort(key=lambda e: (e.priority > 2, -e.duration_minutes))

    for event in flexible_events:
        for minute in range(WORK_DAY_START_MINUTE, WORK_DAY_END_MINUTE):
            if all(schedule.get(minute + i) == "free" for i in range(event.duration_minutes)):
                for i in range(event.duration_minutes):
                    schedule[minute + i] = event.id
                start_time = datetime.combine(base_date, time()) + timedelta(minutes=minute)
                end_time = start_time + timedelta(minutes=event.duration_minutes)
                results.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=start_time, end_time=end_time))
                break 
                
    results.sort(key=lambda x: x.start_time)
    return results

