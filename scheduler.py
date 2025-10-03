# HYBRID SCHEDULER (BUGFIX - ZIRKULÄRE ABHÄNGIGKEIT)
# - Ruft jetzt zuerst `get_coordinates` auf, bevor der `weather_service`
#   für die Vorab-Prüfung von Events aufgerufen wird.

import logging
from ortools.sat.python import cp_model
from datetime import datetime, timedelta, time, date
from models import Event, ScheduledSlot, TaskType, TimePreference, TransportationMode
from typing import List, Dict, Any, Optional, Tuple
from geo_service import get_travel_time_minutes, get_coordinates # get_coordinates importiert
from weather_service import is_bad_weather_forecasted

# =========================================================
# 0. KONSTANTEN UND HELFERKLASSEN
# =========================================================
PLANNING_HORIZON_DAYS = 14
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

TRAVEL_MODE_NAMES = {
    "driving": "Fahrt",
    "walking": "Weg (zu Fuß)",
    "bicycling": "Fahrt (Fahrrad)",
    "transit": "Fahrt (ÖPNV)"
}

class UnsatisfiableSolutionCallback(cp_model.CpSolverSolutionCallback):
    """Callback zur Analyse unlösbarer Konflikte im CP-SAT Solver."""
    def __init__(self, variables: Dict[str, Any], all_events: List[Event]):
        cp_model.CpSolverSolutionCallback.__init__(self)
        self._variables = variables
        self._all_events = all_events
        self.conflicting_events: List[Event] = []

    def on_solution_callback(self): pass
    def OnSolutionCallback(self): pass

    def Stop(self):
        if self.Response().status == cp_model.INFEASIBLE:
            self.conflicting_events = [e for e in self._all_events if e.type == TaskType.APPOINTMENT]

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
        event_date = event.fixed_start_time.date() if event.fixed_start_time else today + timedelta(days=event.planning_window_start_day)
        
        day_offset = (event_date - today).days
        if not (0 <= day_offset < PLANNING_HORIZON_DAYS):
            logging.warning(f"Event '{event.name}' am {event_date} liegt außerhalb des Planungshorizonts und wird ignoriert.")
            is_valid = False
        
        # --- ANGEPASSTE WETTER-PRÜFUNG ---
        if is_valid and event.is_weather_dependent and event.required_location:
            if 0 <= day_offset < WEATHER_FORECAST_HORIZON_DAYS:
                coords = get_coordinates(event.required_location)
                if coords and is_bad_weather_forecasted(coords['lat'], coords['lng'], event_date):
                    logging.warning(f"Wetterabhängige Aufgabe '{event.name}' wird wegen schlechter Vorhersage übersprungen.")
                    is_valid = False
        # --- ENDE ANPASSUNG ---
        
        if is_valid:
            filtered_events.append(event)
    
    if not filtered_events:
        return {"status": "success", "schedule": []}

    if len(filtered_events) > HYBRID_THRESHOLD:
        logging.info(f"Komplexe Anfrage ({len(filtered_events)} Events). Nutze präzisen CP-SAT Solver.")
        return _solve_with_cp_sat(filtered_events, home_location)
    else:
        logging.info(f"Einfache Anfrage ({len(filtered_events)} Events). Nutze schnellen, intelligenten Greedy-Algorithmus.")
        return _solve_with_greedy_algorithm(filtered_events, home_location)

# =========================================================
# 2. TIER 1: CP-SAT SOLVER (PRÄZISE & KOMPLEX)
# =========================================================
def _solve_with_cp_sat(events: List[Event], home_location: str) -> Dict[str, Any]:
    model = cp_model.CpModel()
    today = datetime.now().date()
    
    all_events_with_drives = []
    drive_to_event_map, drive_from_event_map = {}, {}
    for event in events:
        all_events_with_drives.append(event)
        if event.required_location and event.required_location.lower() != home_location.lower():
            mode = event.transportation_mode.value if event.transportation_mode else TransportationMode.DRIVING.value
            event_date = event.fixed_start_time.date() if event.fixed_start_time else today + timedelta(days=event.planning_window_start_day)

            travel_info_to = get_travel_time_minutes(home_location, event.required_location, mode=mode, travel_date=event_date)
            if travel_info_to:
                duration = travel_info_to['duration']
                actual_mode = travel_info_to['mode']
                mode_name = TRAVEL_MODE_NAMES.get(actual_mode, "Fahrt")
                drive_to = Event(id=f"{actual_mode}_to_{event.id}", name=f"{mode_name} zu: {event.name}", type=TaskType.DRIVING, duration_minutes=duration, priority=1)
                all_events_with_drives.append(drive_to)
                drive_to_event_map[drive_to.id] = event.id

            travel_info_from = get_travel_time_minutes(event.required_location, home_location, mode=mode, travel_date=event_date)
            if travel_info_from:
                duration = travel_info_from['duration']
                actual_mode = travel_info_from['mode']
                mode_name = TRAVEL_MODE_NAMES.get(actual_mode, "Fahrt")
                drive_from = Event(id=f"{actual_mode}_from_{event.id}", name=f"{mode_name} von: {event.name}", type=TaskType.DRIVING, duration_minutes=duration, priority=1)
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

    for event_id, variables in event_variables.items():
        event = variables['event']
        start_var, end_var = variables['start_var'], variables['end_var']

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
        for event_id_res, variables_res in event_variables.items():
            start_minute_total = solver.Value(variables_res['start_var'])
            day_index = start_minute_total // MINUTES_PER_DAY
            minute_of_day = start_minute_total % MINUTES_PER_DAY
            event_date = today + timedelta(days=day_index)
            start_time = datetime.combine(event_date, time()) + timedelta(minutes=minute_of_day)
            end_time = start_time + timedelta(minutes=variables_res['event'].duration_minutes)
            results.append(ScheduledSlot(event_id=event_id_res, name=variables_res['event'].name, start_time=start_time, end_time=end_time))
        results.sort(key=lambda x: x.start_time)
        return {"status": "success", "schedule": results}
    
    logging.error(f"CP-SAT Wochen-Solver konnte keine Lösung finden: Status {solver.StatusName(status)}")
    return {"status": "conflict", "conflicting_events": solution_callback.conflicting_events}


# =========================================================
# 3. TIER 2: GREEDY-ALGORITHMUS (INTELLIGENTE HEURISTIK)
# =========================================================
def _get_drive_events_for_task(event: Event, home_location: str, travel_date: date) -> Tuple[Optional[Event], Optional[Event]]:
    """Hilfsfunktion, die Fahrten für ein Event generiert und den besten Modus wählt."""
    drive_to, drive_from = None, None
    if event.required_location and event.required_location.lower() != home_location.lower():
        mode = event.transportation_mode.value if event.transportation_mode else TransportationMode.DRIVING.value

        travel_info_to = get_travel_time_minutes(home_location, event.required_location, mode=mode, travel_date=travel_date)
        if travel_info_to:
            duration = travel_info_to['duration']
            actual_mode = travel_info_to['mode']
            mode_name = TRAVEL_MODE_NAMES.get(actual_mode, "Fahrt")
            drive_to = Event(id=f"{actual_mode}_to_{event.id}", name=f"{mode_name} zu: {event.name}", type=TaskType.DRIVING, duration_minutes=duration, priority=1)
        
        travel_info_from = get_travel_time_minutes(event.required_location, home_location, mode=mode, travel_date=travel_date)
        if travel_info_from:
            duration = travel_info_from['duration']
            actual_mode = travel_info_from['mode']
            mode_name = TRAVEL_MODE_NAMES.get(actual_mode, "Fahrt")
            drive_from = Event(id=f"{actual_mode}_from_{event.id}", name=f"{mode_name} von: {event.name}", type=TaskType.DRIVING, duration_minutes=duration, priority=1)
    return drive_to, drive_from

def _solve_with_greedy_algorithm(events: List[Event], home_location: str) -> Dict[str, Any]:
    schedule: Dict[int, str] = {}
    results: List[ScheduledSlot] = []
    today = datetime.now().date()

    fixed_events = sorted(
        [e for e in events if e.type == TaskType.APPOINTMENT and e.fixed_start_time],
        key=lambda e: e.fixed_start_time
    )
    flexible_events = sorted(
        [e for e in events if e.type != TaskType.APPOINTMENT],
        key=lambda e: (e.priority, -e.duration_minutes)
    )
    
    # Heuristik 1: Feste Termine inkl. Fahrten zuerst blockieren
    for event in fixed_events:
        event_date = event.fixed_start_time.date()
        day_offset = (event_date - today).days
        drive_to, drive_from = _get_drive_events_for_task(event, home_location, event_date)
        
        total_duration = event.duration_minutes
        if drive_to: total_duration += drive_to.duration_minutes
        if drive_from: total_duration += drive_from.duration_minutes
        
        start_minute_of_day = event.fixed_start_time.hour * 60 + event.fixed_start_time.minute
        drive_start_minute = start_minute_of_day - (drive_to.duration_minutes if drive_to else 0)
        start_minute_total = (day_offset * MINUTES_PER_DAY) + drive_start_minute

        is_free = all(schedule.get(start_minute_total + i) is None for i in range(total_duration))
        if not is_free:
            logging.error(f"Greedy-Algorithmus: Unlösbarer Konflikt bei festem Termin '{event.name}'.")
            return {"status": "conflict", "conflicting_events": [event]}
            
        current_minute_total = start_minute_total
        if drive_to:
            for i in range(drive_to.duration_minutes): schedule[current_minute_total + i] = drive_to.id
            results.append(ScheduledSlot(event_id=drive_to.id, name=drive_to.name, start_time=datetime.combine(event_date, time()) + timedelta(minutes=drive_start_minute), end_time=datetime.combine(event_date, time()) + timedelta(minutes=start_minute_of_day)))
            current_minute_total += drive_to.duration_minutes
        
        for i in range(event.duration_minutes): schedule[current_minute_total + i] = event.id
        results.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=event.fixed_start_time, end_time=event.fixed_start_time + timedelta(minutes=event.duration_minutes)))
        current_minute_total += event.duration_minutes

        if drive_from:
            for i in range(drive_from.duration_minutes): schedule[current_minute_total + i] = drive_from.id
            results.append(ScheduledSlot(event_id=drive_from.id, name=drive_from.name, start_time=datetime.combine(event_date, time()) + timedelta(minutes=start_minute_of_day + event.duration_minutes), end_time=datetime.combine(event_date, time()) + timedelta(minutes=start_minute_of_day + event.duration_minutes + drive_from.duration_minutes)))

    # Heuristik 2: Flexible Aufgaben in die Lücken planen
    for event in flexible_events:
        placed = False
        start_day = event.planning_window_start_day or 0
        
        for day in range(start_day, PLANNING_HORIZON_DAYS):
            current_date = today + timedelta(days=day)
            drive_to, drive_from = _get_drive_events_for_task(event, home_location, current_date)
            
            total_duration = event.duration_minutes
            if drive_to: total_duration += drive_to.duration_minutes
            if drive_from: total_duration += drive_from.duration_minutes

            start_win, end_win = TIME_PREFERENCE_WINDOWS.get(event.preferred_time_block, (WORK_DAY_START_MINUTE, WORK_DAY_END_MINUTE))
            
            for minute in range(start_win, end_win - total_duration + 1):
                start_minute_total = day * MINUTES_PER_DAY + minute
                if all(schedule.get(start_minute_total + i) is None for i in range(total_duration)):
                    current_minute_total = start_minute_total
                    
                    if drive_to:
                        for i in range(drive_to.duration_minutes): schedule[current_minute_total + i] = drive_to.id
                        results.append(ScheduledSlot(event_id=drive_to.id, name=drive_to.name, start_time=datetime.combine(current_date, time()) + timedelta(minutes=minute), end_time=datetime.combine(current_date, time()) + timedelta(minutes=minute + drive_to.duration_minutes)))
                        current_minute_total += drive_to.duration_minutes

                    main_event_start_minute_of_day = minute + (drive_to.duration_minutes if drive_to else 0)
                    for i in range(event.duration_minutes): schedule[current_minute_total + i] = event.id
                    results.append(ScheduledSlot(event_id=event.id, name=event.name, start_time=datetime.combine(current_date, time()) + timedelta(minutes=main_event_start_minute_of_day), end_time=datetime.combine(current_date, time()) + timedelta(minutes=main_event_start_minute_of_day + event.duration_minutes)))
                    current_minute_total += event.duration_minutes
                    
                    if drive_from:
                        for i in range(drive_from.duration_minutes): schedule[current_minute_total + i] = drive_from.id
                        results.append(ScheduledSlot(event_id=drive_from.id, name=drive_from.name, start_time=datetime.combine(current_date, time()) + timedelta(minutes=main_event_start_minute_of_day + event.duration_minutes), end_time=datetime.combine(current_date, time()) + timedelta(minutes=main_event_start_minute_of_day + event.duration_minutes + drive_from.duration_minutes)))

                    placed = True
                    break
            if placed:
                break

        if not placed:
            logging.error(f"Greedy-Algorithmus konnte flexible Aufgabe '{event.name}' nirgendwo platzieren.")
    
    results.sort(key=lambda x: x.start_time)
    return {"status": "success", "schedule": results}

