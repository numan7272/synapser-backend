# USER CONTEXT SERVICE (MIT HISTORIE & FIREBASE)
# - Enthält jetzt die Funktionen `add_to_history` und `get_history`.
# - Leitet alle Anfragen an den firebase_service weiter.

from models import UserProfile, ScheduledSlot
from typing import List
import firebase_service

USER_COLLECTION = "users"

def save_user_profile(profile: UserProfile):
    """Leitet die Speicheranfrage für ein Nutzerprofil an den Firebase-Service weiter."""
    profile_data = profile.model_dump()
    firebase_service.save_document(USER_COLLECTION, profile.user_id, profile_data)

def get_user_profile(user_id: str) -> UserProfile | None:
    """Holt ein Nutzerprofil vom Firebase-Service."""
    data = firebase_service.get_document(USER_COLLECTION, user_id)
    if data:
        return UserProfile(**data)
    return None

# --- NEUE FUNKTIONEN FÜR DIE HISTORIE ---

def add_to_history(user_id: str, slots: List[ScheduledSlot]):
    """Fügt abgeschlossene Pläne zur Firebase-Historie hinzu."""
    # Konvertiere die Pydantic-Objekte in Dictionaries, bevor sie an Firebase gesendet werden
    slots_data = [slot.model_dump() for slot in slots]
    firebase_service.add_to_history(user_id, slots_data)

def get_history(user_id: str) -> List[ScheduledSlot]:
    """Holt die Planungshistorie aus Firebase."""
    history_data = firebase_service.get_user_history(user_id)
    # Konvertiere die Dictionaries aus Firebase zurück in Pydantic-Objekte
    return [ScheduledSlot(**data) for data in history_data]

