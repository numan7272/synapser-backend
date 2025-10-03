# SUGGESTION SERVICE (V3.1 - TIMEZONE BUGFIX)
# - BUGFIX: Erstellt den `now`-Zeitstempel jetzt mit expliziter UTC-Zeitzone,
#   um den `TypeError: can't subtract offset-naive and offset-aware datetimes`
#   zu beheben.

import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone # WICHTIG: timezone importieren
from typing import List, Dict, Any

from models import (
    UserProfile,
    ProactiveSuggestion,
    Event,
    TaskType,
    TimePreference,
)

# Schwellenwert: Wie oft muss ein Muster auftreten, damit es als Routine gilt?
MIN_OCCURRENCES_FOR_ROUTINE = 3
HISTORY_WINDOW_DAYS = 90 # Wir betrachten die letzten 3 Monate

def _get_time_preference(hour: int) -> TimePreference | None:
    """Ordnet eine Stunde einer Tageszeit-Präferenz zu."""
    if 5 <= hour < 12:
        return TimePreference.MORNING
    if 12 <= hour < 17:
        return TimePreference.AFTERNOON
    if 17 <= hour < 22:
        return TimePreference.EVENING
    return None

def _find_next_weekday(start_date: datetime, target_weekday: int) -> datetime:
    """Findet das nächste Datum für einen bestimmten Wochentag (0=Montag)."""
    days_ahead = target_weekday - start_date.weekday()
    if days_ahead <= 0:  # Ziel-Wochentag ist bereits vorbei oder heute
        days_ahead += 7
    return start_date + timedelta(days=days_ahead)


def generate_proactive_suggestions(
    profile: UserProfile, history_data: List[Dict[str, Any]]
) -> List[ProactiveSuggestion]:
    """
    Analysiert die Planungshistorie mit intelligenter Gruppierung von Routinen.
    """
    # KORREKTUR: Immer mit UTC-bewussten Zeitstempeln arbeiten
    now = datetime.now(timezone.utc)
    suggestions = []

    # --- INTELLIGENTE GRUPPIERUNGSLOGIK ---
    routines_by_weekday: Dict[int, List[Dict]] = defaultdict(list)

    for item in history_data:
        start_time = item.get("start_time")
        
        # Diese Überprüfung fängt den Fehler jetzt korrekt ab
        if not isinstance(start_time, datetime) or (now - start_time).days > HISTORY_WINDOW_DAYS:
            continue
            
        current_name = item.get("name", "").lower()
        if not current_name or "fahrt" in current_name or "weg" in current_name:
            continue
            
        weekday = start_time.weekday()
        
        matched_routine = None
        for routine in routines_by_weekday[weekday]:
            if current_name in routine['master_name'] or routine['master_name'] in current_name:
                matched_routine = routine
                break
        
        duration = (item["end_time"] - start_time).total_seconds() / 60
        
        if matched_routine:
            matched_routine['count'] += 1
            matched_routine['durations'].append(duration)
            matched_routine['hours'].append(start_time.hour)
        else:
            routines_by_weekday[weekday].append({
                "master_name": current_name,
                "count": 1,
                "durations": [duration],
                "hours": [start_time.hour]
            })

    # --- ANALYSE DER GRUPPIERTEN ROUTINEN ---
    for weekday, routines in routines_by_weekday.items():
        for routine in routines:
            if routine["count"] >= MIN_OCCURRENCES_FOR_ROUTINE:
                
                avg_duration = int(sum(routine["durations"]) / len(routine["durations"]))
                avg_hour = int(sum(routine["hours"]) / len(routine["hours"]))
                display_name = routine["master_name"].capitalize()
                
                next_occurrence_date = _find_next_weekday(now, weekday)
                
                suggested_event = Event(
                    id=f"sugg-event-{uuid.uuid4()}",
                    name=display_name,
                    type=TaskType.TASK,
                    duration_minutes=avg_duration,
                    preferred_time_block=_get_time_preference(avg_hour),
                    planning_window_start_day=(next_occurrence_date.date() - now.date()).days,
                )
                
                weekday_names = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
                
                suggestion = ProactiveSuggestion(
                    suggestion_id=f"sugg-{uuid.uuid4()}",
                    title=f"Wiederkehrende Aktivität: {display_name}?",
                    description=f"Mir ist aufgefallen, dass du oft am {weekday_names[weekday]} '{display_name}' planst. Soll ich das für nächsten {weekday_names[weekday]} wieder für dich einplanen?",
                    event_to_schedule=suggested_event
                )
                suggestions.append(suggestion)

    return suggestions

