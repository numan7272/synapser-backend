# USER CONTEXT SERVICE (MIT RESET-FUNKTION)
# Enthält jetzt eine Funktion zum Löschen der Historie für saubere Tests.

from models import UserProfile, ScheduledSlot
from typing import Dict, List

# In-Memory-Datenbanken
_user_profiles_db: Dict[str, UserProfile] = {}
_planning_history_db: Dict[str, List[ScheduledSlot]] = {}


def save_user_profile(profile: UserProfile):
    """Speichert oder aktualisiert ein Nutzerprofil."""
    _user_profiles_db[profile.user_id] = profile

def get_user_profile(user_id: str) -> UserProfile | None:
    """Holt ein Nutzerprofil."""
    return _user_profiles_db.get(user_id)


def add_to_history(user_id: str, slots: List[ScheduledSlot]):
    """Fügt abgeschlossene Pläne zur Historie eines Nutzers hinzu."""
    if user_id not in _planning_history_db:
        _planning_history_db[user_id] = []
    _planning_history_db[user_id].extend(slots)
    print(f"INFO: {len(slots)} Einträge zur Historie von Nutzer {user_id} hinzugefügt.")

def get_history(user_id: str) -> List[ScheduledSlot]:
    """Holt die gesamte Planungshistorie eines Nutzers."""
    return _planning_history_db.get(user_id, [])

# --- NEUE DEBUG-FUNKTION ---
def clear_history(user_id: str):
    """Löscht die Planungshistorie für einen bestimmten Nutzer (für Testzwecke)."""
    if user_id in _planning_history_db:
        _planning_history_db[user_id] = []
        print(f"INFO: Historie für Nutzer {user_id} wurde gelöscht.")

