# USER CONTEXT SERVICE (FEATURE 40)
# Dies ist eine Simulation einer Datenbank.
# In einer echten Anwendung würde man hier mit z.B. Firestore oder SQL arbeiten.

from models import UserProfile
from typing import Dict
import logging

# Richte einen Logger für dieses Modul ein
logger = logging.getLogger(__name__)

# In-Memory-Datenbank: Ein einfaches Dictionary, das die App-Laufzeit überlebt.
# Der Schlüssel ist die user_id, der Wert ist das UserProfile-Objekt.
_user_profiles_db: Dict[str, UserProfile] = {}


def save_user_profile(profile: UserProfile):
    """Speichert oder aktualisiert ein Nutzerprofil in unserer simulierten DB."""
    logger.info(f"Speichere Profil für Nutzer {profile.user_id}...")
    _user_profiles_db[profile.user_id] = profile
    logger.info(f"Profil gespeichert. Aktuelle DB-Größe: {len(_user_profiles_db)}")


def get_user_profile(user_id: str) -> UserProfile | None:
    """Holt ein Nutzerprofil aus unserer simulierten DB."""
    logger.info(f"Lade Profil für Nutzer {user_id}...")
    return _user_profiles_db.get(user_id)


