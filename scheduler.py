# HYBRID SCHEDULER (VOLLSTÄNDIG)
# Enthält alle Features: Hybrid-Logik, Wetter, Geo, Verkehrsmittel, Mehrtages-Events & Adress-Validierung.

import logging
from ortools.sat.python import cp_model
from datetime import datetime, timedelta, time
from models import Event, ScheduledSlot, TaskType, TimePreference, TransportationMode
from typing import List, Dict
from geo_service import get_travel_time_minutes, get_coordinates
from weather_service import is_bad_weather_forecasted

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

def generate_optimized_schedule(events: List[Event], home_location: str) -> List[ScheduledSlot] | None:
    """
    Dispatcher-Funktion, die den passenden Algorithmus auswählt und den Wetter-Check durchführt.
    """
    if not events:
        return []

    # --- Wetter-Check ---
    filtered_events = []
    tomorrow = datetime.now().date() + timedelta(days=1)
    for event in events:
        if event.is_weather_dependent and event.required_location:
            if is_bad_weather_forecasted(event.required_location, tomorrow):
                logging.warning(f"Wetterabhängige Aufgabe '{event.name}' wird wegen schlechter Vorhersage übersprungen.")
                continue
        filtered_events.append(event)
    
    num_events = len(filtered_events)
    logging.info(f"Hybrid-Scheduler startet mit {num_events} Aufgaben nach Wetter-Check.")

    if num_events == 0:
        return []

    # --- Weiche für den Algorithmus ---
    if num_events < 15:
        logging.info("Nutze Tier 1: CP-SAT Solver.")
        return _solve_with_cp_sat(filtered_events, home_location)
    else:
        logging.info("Nutze Tier 2: Schneller Greedy-Algorithmus.")
        return _solve_with_greedy_algorithm(filtered_events, home_location)


# =========================================================
# 2. TIER 1: CP-SAT SOLVER (HOCHPRÄZISE)
# =========================================================

def _solve_with_cp_sat(events: List[Event], home_location: str) -> List[ScheduledSlot] | None:
    """
    Der hochpräzise Constraint Programming Solver mit allen Features.
    """
    model = cp_model.CpModel()
    
    all_events_with_drives = []
    drive_to_event_map, drive_from_event_map = {}, {}
    for event in events:
        all_events_with_drives.append(event)
        
        is_real_address = False
        if event.required_location:
            if get_coordinates(event.required_location):
                 is_real_address = True

        if event.required_location and is_real_address and event.required_location.lower() != home_location.lower():
            logging.info(f"'{event.required_location}' als echte Adresse erkannt. Berechne Fahrzeit.")
            mode = event.transportation_mode.value if event.transportation_mode else TransportationMode.DRIVING.value
            
            travel_to_minutes = get_travel_time_minutes(home_location, event.required_location, mode=mode)
            if travel_to_minutes:
                drive_to = Event(id=f"drive_to_{event.id}", name=f"Fahrt zu: {event.name}", type=TaskType.DRIVING, duration_minutes=travel_to_minutes, priority=1)
                all_events_with_drives.append(drive_to)
                drive_to_event_map[drive_to.id] = event.id
            
            travel_from_minutes = get_travel_time_minutes(event.required_location, home_location, mode=mode)
            if travel_from_minutes:
                drive_from = Event(id=f"drive_from_{event.id}", name=f"Rückfahrt von: {event.name}", type=TaskType.DRIVING, duration_minutes=travel_from_minutes, priority=1)
                all_events_with_drives.append(drive_from)
                drive_from_event_map[drive_from.id] = event.id
        elif event.required_location:
            logging.info(f"'{event.required_location}' ist keine navigierbare Adresse. Keine Fahrzeit berechnet.")

    event_variables = {}
    intervals = []
    for event in all_events_with_drives:
        start = model.NewIntVar(DAY_START_MINUTE, DAY_END_MINUTE * 7, f'start_{event.id}')
        end = model.NewIntVar(DAY_START_MINUTE, DAY_END_MINUTE * 7, f'end_{event.id}')
        interval = model.NewIntervalVar(start, event.duration_minutes, end, f'interval_{event.id}')
        intervals.append(interval)
        event_variables[event.id] = {'event': event, 'start_var': start, 'end_var': end, 'interval_var': interval}
        
    model.AddNoOverlap(intervals)
    for event_id, variables in event_variables.items():
        event = variables['event']
        start_var, end_var = variables['start_var'], variables['end_var']
        
        if event.type == TaskType.APPOINTMENT and event.fixed_start_time:
            fixed_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
            model.Add(start_var == fixed_minute)
            
        if event.type in [TaskType.TASK, TaskType.DRIVING]:
            task_duration = event.duration_minutes
            day_window_duration = WORK_DAY_END_MINUTE - WORK_DAY_START_MINUTE

            if task_duration <= day_window_duration:
                model.Add(start_var >= WORK_DAY_START_MINUTE)
                model.Add(end_var <= WORK_DAY_END_MINUTE)
            else:
                logging.warning(f"Event '{event.name}' ({task_duration} min) wird als mehrtägiges Event behandelt.")
    
    for drive_to_id, main_event_id in drive_to_event_map.items():
        model.Add(event_variables[drive_to_id]['end_var'] == event_variables[main_event_id]['start_var'])
    for drive_from_id, main_event_id in drive_from_event_map.items():
        model.Add(event_variables[drive_from_id]['start_var'] == event_variables[main_event_id]['end_var'])

    objective_terms = []
    for event_id, variables in event_variables.items():
        event, start_var = variables['event'], variables['start_var']
        priority_weight = (6 - event.priority)
        objective_terms.append(start_var * priority_weight)
        if event.preferred_time_block and event.preferred_time_block in TIME_PREFERENCE_WINDOWS:
            pref_start, pref_end = TIME_PREFERENCE_WINDOWS[event.preferred_time_block]
            is_outside = model.NewBoolVar(f'outside_{event_id}')
            model.Add(start_var < pref_start).OnlyEnforceIf(is_outside)
            model.Add(start_var > pref_end).OnlyEnforceIf(is_outside)
            objective_terms.append(is_outside * 1000)
    model.Minimize(sum(objective_terms))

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
            # --- KORREKTUR HIER ---
            results.append(ScheduledSlot(event_id=event_id, name=variables['event'].name, start_time=start_time, end_time=end_time))
        results.sort(key=lambda x: x.start_time)
        logging.info(f"CP-SAT Solver hat eine Lösung mit Status {solver.StatusName(status)} gefunden.")
        return results
    
    logging.error("CP-SAT Solver konnte keine Lösung finden.")
    return None


# =========================================================
# 3. TIER 2: GREEDY-ALGORITHMUS (SCHNELL)
# =========================================================
def _solve_with_greedy_algorithm(events: List[Event], home_location: str) -> List[ScheduledSlot] | None:
    """
    Ein schneller "gieriger" Algorithmus. HINWEIS: Unterstützt noch keine Fahrten.
    """
    schedule: Dict[int, str] = {i: "free" for i in range(DAY_START_MINUTE, DAY_END_MINUTE + 1)}
    
    fixed_events = [e for e in events if e.type == TaskType.APPOINTMENT and e.fixed_start_time]
    flexible_events = [e for e in events if e.type != TaskType.APPOINTMENT]
    
    base_date = next((e.fixed_start_time.date() for e in fixed_events if e.fixed_start_time), datetime.now().date() + timedelta(days=1))
    results = []

    for event in fixed_events:
        start_minute = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
        for i in range(event.duration_minutes):
            if start_minute + i < DAY_END_MINUTE:
                schedule[start_minute + i] = event.id
        start_time = datetime.combine(base_date, event.fixed_start_time.time())
        end_time = start_time + timedelta(minutes=event.duration_minutes)
        results.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=start_time, end_time=end_time))
        
    flexible_events.sort(key=lambda e: (e.priority > 2, -e.duration_minutes))

    for event in flexible_events:
        for minute in range(WORK_DAY_START_MINUTE, WORK_DAY_END_MINUTE):
            if all(schedule.get(minute + i) == "free" for i in range(event.duration_minutes)):
                for i in range(event.duration_minutes):
                    if minute + i < DAY_END_MINUTE:
                        schedule[minute + i] = event.id
                start_time = datetime.combine(base_date, time()) + timedelta(minutes=minute)
                end_time = start_time + timedelta(minutes=event.duration_minutes)
                results.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=start_time, end_time=end_time))
                break 
                
    results.sort(key=lambda x: x.start_time)
    logging.info(f"Greedy-Algorithmus hat einen Plan mit {len(results)} Slots erstellt.")
    return results
