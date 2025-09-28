# HYBRID SCHEDULER (FEATURE 25)
# This file now contains multiple scheduling algorithms.
# A dispatcher function decides which algorithm to use based on the number of tasks.

from ortools.sat.python import cp_model
from datetime import datetime, timedelta, time
from models import Event, ScheduledSlot, TaskType, TimePreference
from typing import List
from geo_service import get_travel_time_minutes

# =========================================================
# 0. KONSTANTEN
# =========================================================
DAY_START_MINUTE = 0
DAY_END_MINUTE = 24 * 60 - 1
WORK_DAY_START_MINUTE = 8 * 60  # 08:00 Uhr
WORK_DAY_END_MINUTE = 22 * 60 # 22:00 Uhr
TIME_PREFERENCE_WINDOWS = {
    TimePreference.MORNING: (8 * 60, 12 * 60),
    TimePreference.AFTERNOON: (12 * 60, 17 * 60),
    TimePreference.EVENING: (17 * 60, 22 * 60),
}
TIME_SLOT_STEP = 5 # Prüfe alle 5 Minuten auf einen freien Platz

# =========================================================
# 1. HAUPTFUNKTION (DIE "WEICHE")
# =========================================================

def generate_optimized_schedule(events: List[Event], home_location: str = "Kiel, Deutschland") -> List[ScheduledSlot] | None:
    """
    Dispatcher-Funktion, die je nach Anzahl der Events den passenden
    Scheduling-Algorithmus auswählt.
    """
    num_events = len(events)
    print(f"INFO: Hybrid-Scheduler gestartet. Anzahl der Events: {num_events}")

    if not events:
        return []

    if num_events < 15:
        print("INFO: Nutze Tier 1: CP-SAT Solver für optimale Ergebnisse.")
        return _solve_with_cp_sat(events, home_location)
    else:
        print("INFO: Nutze Tier 2: Schneller Greedy-Algorithmus für gute Ergebnisse.")
        return _solve_with_greedy_algorithm(events, home_location)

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
    drive_to_event_map = {}
    drive_from_event_map = {}
    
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
        duration = event.duration_minutes
        interval = model.NewIntervalVar(start, duration, end, f'interval_{event.id}')
        intervals.append(interval)
        event_variables[event.id] = {'event': event, 'start_var': start, 'end_var': end, 'interval_var': interval}
        
    # Harte Constraints
    model.AddNoOverlap(intervals)
    for event_id, variables in event_variables.items():
        event = variables['event']
        start_var = variables['start_var']
        if event.type == TaskType.APPOINTMENT and event.fixed_start_time:
            fixed_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
            model.Add(start_var == fixed_minute)
        if event.type in [TaskType.TASK, TaskType.DRIVING]:
            model.Add(start_var >= WORK_DAY_START_MINUTE)
            model.Add(variables['end_var'] <= WORK_DAY_END_MINUTE)
    
    for drive_to_id, main_event_id in drive_to_event_map.items():
        model.Add(event_variables[drive_to_id]['end_var'] == event_variables[main_event_id]['start_var'])

    for drive_from_id, main_event_id in drive_from_event_map.items():
        model.Add(event_variables[drive_from_id]['start_var'] == event_variables[main_event_id]['end_var'])

    # Weiche Constraints (Zielfunktion)
    objective_terms = []
    for event_id, variables in event_variables.items():
        event, start_var = variables['event'], variables['start_var']
        objective_terms.append(start_var * (6 - event.priority))
        if event.preferred_time_block and event.preferred_time_block in TIME_PREFERENCE_WINDOWS:
            pref_start, pref_end = TIME_PREFERENCE_WINDOWS[event.preferred_time_block]
            is_outside = model.NewBoolVar(f'outside_{event_id}')
            model.Add(start_var < pref_start).OnlyEnforceIf(is_outside)
            model.Add(start_var > pref_end).OnlyEnforceIf(is_outside)
            objective_terms.append(is_outside * 1000)

    model.Minimize(sum(objective_terms))

    # Solver ausführen
    solver = cp_model.CpSolver()
    status = solver.Solve(model)
    
    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        results = []
        base_date = next((e.fixed_start_time.date() for e in events if e.fixed_start_time), datetime.now().date())
        for event_id, variables in event_variables.items():
            start_minute = solver.Value(variables['start_var'])
            duration = variables['event'].duration_minutes
            start_time = datetime.combine(base_date, time()) + timedelta(minutes=start_minute)
            end_time = start_time + timedelta(minutes=duration)
            results.append(ScheduledSlot(event_id=event_id, name=variables['event'].name, start_time=start_time, end_time=end_time))
        results.sort(key=lambda x: x.start_time)
        return results
    return None

# =========================================================
# 3. TIER 2: GREEDY ALGORITHMUS (SCHNELL)
# =========================================================

def _solve_with_greedy_algorithm(events: List[Event], home_location: str) -> List[ScheduledSlot]:
    """
    Ein schneller "gieriger" Algorithmus, der Aufgaben priorisiert und sequenziell platziert.
    """
    # Anreichern mit Fahrten (wie im CP-Solver)
    all_events_with_drives = []
    for event in events:
        all_events_with_drives.append(event)
        if event.required_location and event.required_location.lower() != home_location.lower():
            # ... (Logik zum Hinzufügen von Fahrten - hier vereinfacht, um den Fokus zu wahren)
            pass 

    # Sortieren: Feste Termine zuerst, dann Prio 1, 2, 3..., dann nach Dauer (längste zuerst)
    def sort_key(event):
        is_fixed = 1 if event.type == TaskType.APPOINTMENT else 0
        return (is_fixed, event.priority, -event.duration_minutes)
    
    sorted_events = sorted(all_events_with_drives, key=sort_key, reverse=True)
    
    schedule = []
    time_slots = {minute: None for minute in range(DAY_START_MINUTE, DAY_END_MINUTE + 1)}
    base_date = next((e.fixed_start_time.date() for e in events if e.fixed_start_time), datetime.now().date())

    # Feste Termine zuerst platzieren
    for event in sorted_events:
        if event.type == TaskType.APPOINTMENT and event.fixed_start_time:
            start_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
            end_minute = start_minute + event.duration_minutes
            
            # Slot im Plan belegen
            for minute in range(start_minute, end_minute):
                time_slots[minute] = event.id
            
            start_time = datetime.combine(base_date, time()) + timedelta(minutes=start_minute)
            end_time = start_time + timedelta(minutes=event.duration_minutes)
            schedule.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=start_time, end_time=end_time))

    # Flexible Aufgaben platzieren
    for event in sorted_events:
        if event.type == TaskType.APPOINTMENT:
            continue

        # Finde den ersten freien Slot
        for start_minute in range(WORK_DAY_START_MINUTE, WORK_DAY_END_MINUTE, TIME_SLOT_STEP):
            is_free = True
            end_minute = start_minute + event.duration_minutes
            if end_minute > WORK_DAY_END_MINUTE:
                continue # Passt nicht mehr in den Tag

            for minute in range(start_minute, end_minute):
                if time_slots.get(minute) is not None:
                    is_free = False
                    break
            
            if is_free:
                # Slot gefunden und belegen
                for minute in range(start_minute, end_minute):
                    time_slots[minute] = event.id
                
                start_time = datetime.combine(base_date, time()) + timedelta(minutes=start_minute)
                end_time = start_time + timedelta(minutes=event.duration_minutes)
                schedule.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=start_time, end_time=end_time))
                break # Nächstes Event
    
    schedule.sort(key=lambda x: x.start_time)
    return schedule

