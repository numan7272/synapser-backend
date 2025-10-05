# FIREBASE SERVICE (V1 - FEATURE 80)
# - Dient als zentrale, serverseitige Schnittstelle zu Firebase Firestore.
# - Nutzt das Firebase Admin SDK für sichere Authentifizierung.
# - Enthält Logik, um zwischen lokaler Entwicklung und Cloud-Deployment zu unterscheiden.
# - Bietet Funktionen zum Speichern und Abrufen von Nutzerdaten und Planungshistorien.
# - BUGFIX: Fehlender `datetime` import wurde hinzugefügt.
# - UPDATE: Veralteter `where`-Aufruf wurde auf die empfohlene Keyword-Syntax umgestellt.

import os
import logging
from datetime import datetime, timedelta, timezone

import firebase_admin
from firebase_admin import credentials, firestore
from dotenv import load_dotenv

# Lade Umgebungsvariablen (insbesondere für lokale Entwicklung)
load_dotenv()

# =========================================================
# 1. FIREBASE INITIALISIERUNG (INTELLIGENT)
# =========================================================

# Lese die neue Umgebungsvariable, um den Modus zu bestimmen
ENV_MODE = os.getenv("ENV_MODE", "prod") # Standard ist 'prod', wenn nicht gesetzt

try:
    if not firebase_admin._apps: # Verhindert Re-Initialisierung
        if ENV_MODE == "local":
            logging.warning("Firebase Admin SDK wird im LOKALEN Modus initialisiert.")
            # Stellen Sie sicher, dass der Pfad zur Service-Account-Datei korrekt ist
            cred = credentials.Certificate("synapser-firebase-adminsdk.json")
            firebase_admin.initialize_app(cred)
        else:
            logging.warning("Firebase Admin SDK wird im PRODUKTIONS-Modus initialisiert.")
            # Im Produktionsmodus (z.B. Google Cloud Run) wird die Konfiguration automatisch erkannt
            firebase_admin.initialize_app()

    db = firestore.client()
    logging.info("Firebase Admin SDK erfolgreich initialisiert.")

except Exception as e:
    logging.error(f"FEHLER bei der Initialisierung des Firebase Admin SDK: {e}")
    db = None

# =========================================================
# 2. DATENBANK-FUNKTIONEN
# =========================================================

def get_document(collection: str, document_id: str) -> dict | None:
    """Holt ein einzelnes Dokument aus einer Firestore-Collection."""
    if not db:
        logging.error("Firestore-Client nicht initialisiert. get_document fehlgeschlagen.")
        return None
    try:
        doc_ref = db.collection(collection).document(document_id)
        doc = doc_ref.get()
        return doc.to_dict() if doc.exists else None
    except Exception as e:
        logging.error(f"Fehler beim Abrufen des Dokuments '{document_id}' aus '{collection}': {e}")
        return None

def save_document(collection: str, document_id: str, data: dict):
    """Speichert oder überschreibt ein Dokument in einer Firestore-Collection."""
    if not db:
        logging.error("Firestore-Client nicht initialisiert. save_document fehlgeschlagen.")
        return
    try:
        db.collection(collection).document(document_id).set(data)
    except Exception as e:
        logging.error(f"Fehler beim Speichern des Dokuments '{document_id}' in '{collection}': {e}")


def add_to_history(user_id: str, schedule_slots: list):
    """Fügt einen abgeschlossenen Plan zur Historie eines Nutzers hinzu."""
    if not db:
        logging.error("Firestore-Client nicht initialisiert. add_to_history fehlgeschlagen.")
        return
    try:
        history_ref = db.collection("users").document(user_id).collection("history")
        for slot in schedule_slots:
            slot_with_timestamp = slot.copy()
            # Firestore speichert Timestamps am besten als native datetime-Objekte
            slot_with_timestamp['saved_at'] = datetime.now(timezone.utc)
            history_ref.add(slot_with_timestamp)
        logging.info(f"{len(schedule_slots)} Einträge zur Historie von Nutzer '{user_id}' hinzugefügt.")
    except Exception as e:
        logging.error(f"Fehler beim Hinzufügen zur Historie für Nutzer '{user_id}': {e}")


def get_user_history(user_id: str, days: int = 90) -> list:
    """
    Holt die Planungshistorie eines Nutzers für den angegebenen Zeitraum.
    Konvertiert Firestore Timestamps zurück in Python datetime-Objekte.
    """
    if not db:
        logging.error("Firestore-Client nicht initialisiert. get_user_history fehlgeschlagen.")
        return []

    try:
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
        history_ref = (
            db.collection("users")
            .document(user_id)
            .collection("history")
            # KORREKTUR: Umstellung auf die moderne Keyword-Syntax für "where"-Filter
            .where(field_path="start_time", op_string=">=", value=cutoff_date)
            .order_by("start_time")
            .stream()
        )

        history_list = []
        for doc in history_ref:
            data = doc.to_dict()
            # Manuelle Konvertierung der Timestamp-Felder, falls nötig
            if 'start_time' in data and not isinstance(data['start_time'], datetime):
                data['start_time'] = data['start_time'].replace(tzinfo=timezone.utc)
            if 'end_time' in data and not isinstance(data['end_time'], datetime):
                data['end_time'] = data['end_time'].replace(tzinfo=timezone.utc)
            history_list.append(data)
            
        logging.info(f"{len(history_list)} Einträge aus der Historie für Nutzer '{user_id}' geladen.")
        return history_list
    except Exception as e:
        logging.error(f"Fehler beim Abrufen der Historie für Nutzer '{user_id}': {e}")
        return []
