# FIREBASE SERVICE (FEATURE 50)
# Dies ist die unterste Schicht, die direkt mit Firebase Firestore kommuniziert.

import firebase_admin
from firebase_admin import credentials, firestore
from typing import Dict, Any, List
import logging

# --- Initialisierung ---
# Dieser Code wird nur einmal beim Start der App ausgeführt.
try:
    # Stellt sicher, dass die App nicht mehrfach initialisiert wird, was beim
    # automatischen Neuladen des Servers passieren kann.
    if not firebase_admin._apps:
        cred = credentials.Certificate("firebase-credentials.json")
        firebase_admin.initialize_app(cred)
    
    db = firestore.client()
    logging.info("Firebase-Verbindung erfolgreich hergestellt.")
except FileNotFoundError:
    logging.fatal("FATAL: `firebase-credentials.json` nicht gefunden. Die Datenbankverbindung ist inaktiv.")
    db = None
except Exception as e:
    logging.fatal(f"FATAL: Firebase-Initialisierung fehlgeschlagen: {e}")
    db = None

def save_document(collection: str, doc_id: str, data: Dict[str, Any]):
    """Speichert ein Dokument in einer bestimmten Collection."""
    if not db:
        logging.error("Firestore ist nicht initialisiert. Speichern fehlgeschlagen.")
        return
    try:
        db.collection(collection).document(doc_id).set(data)
        logging.info(f"Dokument '{doc_id}' in Collection '{collection}' erfolgreich gespeichert.")
    except Exception as e:
        logging.error(f"Fehler beim Speichern von Dokument '{doc_id}': {e}")

def get_document(collection: str, doc_id: str) -> Dict[str, Any] | None:
    """Holt ein Dokument aus einer bestimmten Collection."""
    if not db:
        logging.error("Firestore ist nicht initialisiert. Abrufen fehlgeschlagen.")
        return None
    try:
        doc = db.collection(collection).document(doc_id).get()
        if doc.exists:
            return doc.to_dict()
        else:
            logging.warning(f"Dokument '{doc_id}' in Collection '{collection}' nicht gefunden.")
            return None
    except Exception as e:
        logging.error(f"Fehler beim Abrufen von Dokument '{doc_id}': {e}")
        return None

def add_to_history(user_id: str, history_items: List[Dict[str, Any]]):
    """Fügt Einträge zur 'history'-Subcollection eines Nutzers hinzu."""
    if not db:
        logging.error("Firestore ist nicht initialisiert. Hinzufügen zur Historie fehlgeschlagen.")
        return
    try:
        history_ref = db.collection("users").document(user_id).collection("history")
        for item in history_items:
            history_ref.add(item)
        logging.info(f"{len(history_items)} Einträge zur Historie von Nutzer '{user_id}' hinzugefügt.")
    except Exception as e:
        logging.error(f"Fehler beim Hinzufügen zur Historie für Nutzer '{user_id}': {e}")

def get_history(user_id: str) -> List[Dict[str, Any]]:
    """Holt die Planungshistorie eines Nutzers."""
    if not db:
        logging.error("Firestore ist nicht initialisiert. Abrufen der Historie fehlgeschlagen.")
        return []
    try:
        history_ref = db.collection("users").document(user_id).collection("history")
        docs = history_ref.order_by("start_time", direction=firestore.Query.DESCENDING).limit(100).stream()
        return [doc.to_dict() for doc in docs]
    except Exception as e:
        logging.error(f"Fehler beim Abrufen der Historie für Nutzer '{user_id}': {e}")
        return []
