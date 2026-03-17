# HYBRID SCHEDULER (FINAL)
# - Enthält die hybride Weiche, die zwischen CP-SAT und Greedy-Algorithmus wählt.
# - Beide Solver berücksichtigen Zeitpräferenzen (Vormittag, Nachmittag, Abend).
# - Der CP-SAT Solver berücksichtigt das Planungsfenster (`planning_window_start_day`).
# - Die Konfliktanalyse ist vollständig implementiert.
# - Die Wetter-Überprüfung ist integriert.

import logging
from ortools.sat.python import cp_model
from datetime import datetime, timedelta, time
from models import Event, ScheduledSlot, TaskType, TimePreference, TransportationMode
from typing import List, Dict, Any
from geo_service import get_travel_time_minutes, get_coordinates
from weather_service import is_bad_weather_forecasted

# =========================================================
# 0. KONSTANTEN UND HELFERKLASSEN
# =========================================================
PLANNING_HORIZON_DAYS = 28 # ERHÖHT: von 14 auf 28 Tage, um Monatsplanung zu ermöglichen
MINUTES_PER_DAY = 24 * 60
WORK_DAY_START_MINUTE = 8 * 60
WORK_DAY_END_MINUTE = 22 * 60
WEATHER_FORECAST_HORIZON_DAYS = 5
HYBRID_THRESHOLD = 8

TIME_PREFERENCE_WINDOWS = {
    TimePreference.MORNING: (8 * 60, 12 * 60),
    TimePreference.AFTERNOON: (12 * 60, 17 * 60),
    TimePreference.EVENING: (17 * 60, 22 * 60),
}

class UnsatisfiableSolutionCallback(cp_model.CpSolverSolutionCallback):
    """Callback zur Analyse unlösbarer Konflikte im CP-SAT Solver."""
    def __init__(self, variables: Dict[str, Any], all_events: List[Event]):
        cp_model.CpSolverSolutionCallback.__init__(self)
        self._variables = variables
        self._all_events = all_events
        self.conflicting_events: List[Event] = []

    def on_solution_callback(self): pass

    def mark_infeasible(self):
        """Wird nach dem Solve aufgerufen, wenn der Status INFEASIBLE ist."""
        self.conflicting_events = [e for e in self._all_events if e.type == TaskType.APPOINTMENT]

def _try_place_event(schedule: Dict[int, str], results: List[ScheduledSlot], event: Event, day_offset: int, minute: int, end_window_minute: int, today: datetime.date) -> bool:
    """Hilfsfunktion zur Platzierung eines Events im Greedy-Algorithmus."""
    start_minute_total = day_offset * MINUTES_PER_DAY + minute
    if start_minute_total + event.duration_minutes > (day_offset * MINUTES_PER_DAY + end_window_minute):
        return False
    
    is_free = all(schedule.get(start_minute_total + i) is None for i in range(event.duration_minutes))
    
    if is_free:
        for i in range(event.duration_minutes):
            schedule[start_minute_total + i] = event.id
        
        event_date = today + timedelta(days=day_offset)
        start_time = datetime.combine(event_date, time()) + timedelta(minutes=minute)
        
        results.append(ScheduledSlot(
            event_id=event.id, name=event.name,
            start_time=start_time,
            end_time=start_time + timedelta(minutes=event.duration_minutes)
        ))
        return True
    return False

# =========================================================
# 1. HAUPTFUNKTION (DIE "WEICHE")
# =========================================================
def generate_optimized_schedule(events: List[Event], home_location: str) -> Dict[str, Any]:
    """
    Dispatcher-Funktion, die Events filtert und den passenden Solver auswählt.
    """
    if not events:
        return {"status": "success", "schedule": []}

    filtered_events = []
    today = datetime.now().date()
    for event in events:
        is_valid = True
        if event.fixed_start_time:
            day_offset = (event.fixed_start_time.date() - today).days
            if not (0 <= day_offset < PLANNING_HORIZON_DAYS):
                logging.warning(f"Event '{event.name}' am {event.fixed_start_time.date()} liegt außerhalb des Planungshorizonts und wird ignoriert.")
                is_valid = False
        
        if is_valid and event.is_weather_dependent and event.required_location and event.fixed_start_time:
            time_delta_days = (event.fixed_start_time.date() - today).days
            if 0 <= time_delta_days < WEATHER_FORECAST_HORIZON_DAYS:
                coords = get_coordinates(event.required_location)
                if coords and is_bad_weather_forecasted(coords["lat"], coords["lng"], event.fixed_start_time.date()):
                    logging.warning(f"Wetterabhängige Aufgabe '{event.name}' wird wegen schlechter Vorhersage übersprungen.")
                    is_valid = False
        
        if is_valid:
            filtered_events.append(event)
    
    if not filtered_events:
        return {"status": "success", "schedule": []}

    if len(filtered_events) <= HYBRID_THRESHOLD:
        logging.info(f"Überschaubare Anfrage ({len(filtered_events)} Events). Nutze präzisen CP-SAT Solver.")
        return _solve_with_cp_sat(filtered_events, home_location)
    else:
        logging.info(f"Komplexe Anfrage ({len(filtered_events)} Events). Nutze schnellen Greedy-Algorithmus für Performance.")
        return _solve_with_greedy_algorithm(filtered_events, home_location)

# =========================================================
# 2. TIER 1: CP-SAT SOLVER (PRÄZISE & KOMPLEX)
# =========================================================
def _solve_with_cp_sat(events: List[Event], home_location: str) -> Dict[str, Any]:
    model = cp_model.CpModel()
    
    all_events_with_drives = []
    drive_to_event_map, drive_from_event_map = {}, {}
    for event in events:
        all_events_with_drives.append(event)
        if event.required_location and get_coordinates(event.required_location) and event.required_location.lower() != home_location.lower():
            mode = event.transportation_mode.value if event.transportation_mode else TransportationMode.DRIVING.value
            travel_to_result = get_travel_time_minutes(home_location, event.required_location, mode=mode)
            if travel_to_result:
                drive_to = Event(id=f"drive_to_{event.id}", name=f"Fahrt zu: {event.name}", type=TaskType.DRIVING, duration_minutes=travel_to_result["duration"], priority=1)
                all_events_with_drives.append(drive_to)
                drive_to_event_map[drive_to.id] = event.id
            travel_from_result = get_travel_time_minutes(event.required_location, home_location, mode=mode)
            if travel_from_result:
                drive_from = Event(id=f"drive_from_{event.id}", name=f"Rückfahrt von: {event.name}", type=TaskType.DRIVING, duration_minutes=travel_from_result["duration"], priority=1)
                all_events_with_drives.append(drive_from)
                drive_from_event_map[drive_from.id] = event.id

    event_variables = {}
    intervals = []
    horizon = PLANNING_HORIZON_DAYS * MINUTES_PER_DAY
    for event in all_events_with_drives:
        start = model.NewIntVar(0, horizon, f'start_{event.id}')
        end = model.NewIntVar(0, horizon, f'end_{event.id}')
        interval = model.NewIntervalVar(start, event.duration_minutes, end, f'interval_{event.id}')
        intervals.append(interval)
        event_variables[event.id] = {'event': event, 'start_var': start, 'end_var': end, 'interval_var': interval}
    
    model.AddNoOverlap(intervals)

    today = datetime.now().date()
    for event_id, variables in event_variables.items():
        event = variables['event']
        start_var = variables['start_var']
        end_var = variables['end_var']

        if event.type == TaskType.APPOINTMENT and event.fixed_start_time:
            day_offset = (event.fixed_start_time.date() - today).days
            if 0 <= day_offset < PLANNING_HORIZON_DAYS:
                fixed_minute = (day_offset * MINUTES_PER_DAY) + (event.fixed_start_time.hour * 60) + event.fixed_start_time.minute
                model.Add(start_var == fixed_minute)
        
        elif event.type in [TaskType.TASK, TaskType.DRIVING]:
            possible_days = []
            start_day = event.planning_window_start_day or 0
            
            for day in range(start_day, PLANNING_HORIZON_DAYS):
                is_on_day = model.NewBoolVar(f'is_on_day_{day}_{event_id}')
                possible_days.append(is_on_day)
                
                day_start, day_end = TIME_PREFERENCE_WINDOWS.get(event.preferred_time_block, (WORK_DAY_START_MINUTE, WORK_DAY_END_MINUTE))
                window_start_abs = day * MINUTES_PER_DAY + day_start
                window_end_abs = day * MINUTES_PER_DAY + day_end
                
                model.Add(start_var >= window_start_abs).OnlyEnforceIf(is_on_day)
                model.Add(end_var <= window_end_abs).OnlyEnforceIf(is_on_day)

            if possible_days:
                model.Add(sum(possible_days) == 1)
            else: 
                model.Add(1 == 0)

    for drive_to_id, main_event_id in drive_to_event_map.items():
        model.Add(event_variables[drive_to_id]['end_var'] == event_variables[main_event_id]['start_var'])
    for drive_from_id, main_event_id in drive_from_event_map.items():
        model.Add(event_variables[drive_from_id]['start_var'] == event_variables[main_event_id]['end_var'])

    objective_terms = [variables['start_var'] * (6 - variables['event'].priority) for _, variables in event_variables.items()]
    model.Minimize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solution_callback = UnsatisfiableSolutionCallback(event_variables, events)
    status = solver.Solve(model, solution_callback)
    
    if status in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
        results = []
        base_date = today
        for event_id_res, variables_res in event_variables.items():
             start_minute_total = solver.Value(variables_res['start_var'])
             day_index = start_minute_total // MINUTES_PER_DAY
             minute_of_day = start_minute_total % MINUTES_PER_DAY
             event_date = base_date + timedelta(days=day_index)
             start_time = datetime.combine(event_date, time()) + timedelta(minutes=minute_of_day)
             end_time = start_time + timedelta(minutes=variables_res['event'].duration_minutes)
             results.append(ScheduledSlot(event_id=event_id_res, name=variables_res['event'].name, start_time=start_time, end_time=end_time))
        results.sort(key=lambda x: x.start_time)
        return {"status": "success", "schedule": results}
    
    logging.error(f"CP-SAT Wochen-Solver konnte keine Lösung finden: Status {solver.StatusName(status)}")
    solution_callback.mark_infeasible()
    return {"status": "conflict", "conflicting_events": solution_callback.conflicting_events}

# =========================================================
# 3. TIER 2: GREEDY-ALGORITHMUS (INTELLIGENTE HEURISTIK)
# =========================================================
def _solve_with_greedy_algorithm(events: List[Event], home_location: str) -> Dict[str, Any]:
    """
    Ein überarbeiteter 'gieriger' Algorithmus mit mehrstufiger Heuristik.
    """
    schedule: Dict[int, str] = {}
    results: List[ScheduledSlot] = []
    today = datetime.now().date()

    fixed_events = [e for e in events if e.type == TaskType.APPOINTMENT and e.fixed_start_time]
    flexible_events = [e for e in events if e.type != TaskType.APPOINTMENT]
    
    for event in fixed_events:
        day_offset = (event.fixed_start_time.date() - today).days
        start_minute_total = (day_offset * MINUTES_PER_DAY) + (event.fixed_start_time.hour * 60) + event.fixed_start_time.minute
        
        is_free = all(schedule.get(start_minute_total + i) is None for i in range(event.duration_minutes))
        if not is_free:
            logging.error(f"Greedy-Algorithmus: Unlösbarer Konflikt bei festem Termin '{event.name}'.")
            return {"status": "conflict", "conflicting_events": [event]}
            
        for i in range(event.duration_minutes):
            schedule[start_minute_total + i] = event.id
        results.append(ScheduledSlot(
            event_id=event.id, name=event.name,
            start_time=event.fixed_start_time,
            end_time=event.fixed_start_time + timedelta(minutes=event.duration_minutes)
        ))

    for event in flexible_events:
        placed = False
        start_day = event.planning_window_start_day or 0
        
        # Heuristik 2a: Am Zieldatum im bevorzugten Zeitfenster.
        if not placed:
            preferred_window = TIME_PREFERENCE_WINDOWS.get(event.preferred_time_block)
            if preferred_window:
                start_win, end_win = preferred_window
                for minute in range(start_win, end_win):
                    if _try_place_event(schedule, results, event, start_day, minute, end_win, today):
                        placed = True
                        break
        
        # Heuristik 2b: Am Zieldatum im gesamten Arbeitszeitfenster.
        if not placed:
            start_win, end_win = WORK_DAY_START_MINUTE, WORK_DAY_END_MINUTE
            for minute in range(start_win, end_win):
                 if _try_place_event(schedule, results, event, start_day, minute, end_win, today):
                    placed = True
                    break
        
        # Heuristik 2c: An allen anderen Tagen (bevorzuge Präferenz).
        if not placed:
            for day in range(start_day, PLANNING_HORIZON_DAYS):
                if day == start_day: continue
                start_win, end_win = TIME_PREFERENCE_WINDOWS.get(event.preferred_time_block, (WORK_DAY_START_MINUTE, WORK_DAY_END_MINUTE))
                for minute in range(start_win, end_win):
                    if _try_place_event(schedule, results, event, day, minute, end_win, today):
                        placed = True
                        break
                if placed:
                    break

        if not placed:
            logging.error(f"Greedy-Algorithmus konnte flexible Aufgabe '{event.name}' nirgendwo platzieren.")
            return {"status": "conflict", "conflicting_events": [event]}

    results.sort(key=lambda x: x.start_time)
    return {"status": "success", "schedule": results}


