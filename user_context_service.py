# USER CONTEXT SERVICE (FEATURE 50 - FIREBASE-ANBINDUNG)
# Diese Datei speichert nichts mehr selbst. Sie ist jetzt eine "Brücke"
# zwischen der Business-Logik (main.py) und dem Datenspeicher (firebase_service.py).

from models import UserProfile, ScheduledSlot
from typing import List
import firebase_service # NEU

USER_COLLECTION = "users"

def save_user_profile(profile: UserProfile):
    """Leitet die Speicheranfrage an den Firebase-Service weiter."""
    # Konvertiere Pydantic-Modell in ein Dictionary für Firebase
    # mode='json' ist wichtig, um z.B. datetime-Objekte korrekt zu serialisieren
    profile_data = profile.model_dump(mode='json')
    firebase_service.save_document(USER_COLLECTION, profile.user_id, profile_data)

def get_user_profile(user_id: str) -> UserProfile | None:
    """Holt ein Nutzerprofil vom Firebase-Service."""
    data = firebase_service.get_document(USER_COLLECTION, user_id)
    if data:
        # Pydantic kann aus einem Dictionary wieder ein Objekt erstellen
        return UserProfile(**data)
    return None

def add_to_history(user_id: str, slots: List[ScheduledSlot]):
    """Fügt abgeschlossene Pläne zur Firebase-Historie hinzu."""
    # Konvertiere die Liste von Pydantic-Objekten in eine Liste von Dictionaries
    slots_data = [slot.model_dump(mode='json') for slot in slots]
    firebase_service.add_to_history(user_id, slots_data)

def get_history(user_id: str) -> List[ScheduledSlot]:
    """Holt die Planungshistorie aus Firebase."""
    history_data = firebase_service.get_history(user_id)
    # Konvertiere die Liste von Dictionaries zurück in eine Liste von Pydantic-Objekten
    return [ScheduledSlot(**data) for data in history_data]

# Die clear_history Funktion aus dem In-Memory-Speicher wird nicht mehr benötigt,
# da wir Daten jetzt persistent in der Firebase Console verwalten können.

