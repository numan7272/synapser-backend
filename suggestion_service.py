# SUGGESTION SERVICE (FEATURE 42)
# Das "Gehirn" für proaktive Vorschläge.

from collections import defaultdict
from datetime import datetime, timedelta
from models import Event, UserProfile, ScheduledSlot
from typing import List

# Vereinfachte Annahme: Wir betrachten nur die letzten 30 Tage der Historie
HISTORY_WINDOW_DAYS = 30

def generate_proactive_suggestions(profile: UserProfile, history: List[ScheduledSlot]) -> List[str]:
    """
    Analysiert die Planungshistorie eines Nutzers und generiert kontextbezogene Vorschläge.
    """
    suggestions = []
    now = datetime.now()
    
    # --- Logik 1: Wiederkehrende Aktivitäten erkennen ---
    
    # Wir zählen, wie oft eine Aktivität an einem bestimmten Wochentag vorkommt
    # z.B. {'Joggen': {1: 3}} -> "Joggen" wurde 3x an einem Dienstag (1) geplant
    activity_weekday_counts = defaultdict(lambda: defaultdict(int))
    
    for slot in history:
        # Ignoriere Fahrten und zu alte Einträge
        if "fahrt zu" in slot.name.lower() or "rückfahrt von" in slot.name.lower():
            continue
        if (now - slot.start_time).days > HISTORY_WINDOW_DAYS:
            continue
            
        weekday = slot.start_time.weekday() # Montag = 0, Sonntag = 6
        activity_name = slot.name
        activity_weekday_counts[activity_name][weekday] += 1

    # Finde Muster (Aktivität wurde mehr als einmal am selben Wochentag geplant)
    for name, weekdays in activity_weekday_counts.items():
        for day, count in weekdays.items():
            if count > 1:
                weekday_names = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
                suggestion = f"Du planst oft '{name}' für einen {weekday_names[day]}. Soll ich das für nächsten {weekday_names[day]} wieder einplanen?"
                suggestions.append(suggestion)

    # --- Zukünftige Logik könnte hier hinzugefügt werden ---
    # z.B. "Du hast lange kein Hobby mehr geplant, wie wäre es mit [Hobby]?"
    
    return suggestions
