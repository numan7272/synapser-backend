# AUTH SERVICE (FEATURE 51)
# Enthält die gesamte Logik für Registrierung, Login und Token-Verifizierung.

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from datetime import datetime, timedelta, timezone
import os
from dotenv import load_dotenv

from models import UserProfile, TokenData
import firebase_service

# Lade Umgebungsvariablen
load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise ValueError("SECRET_KEY nicht gefunden. Bitte in .env Datei setzen.")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 30))

# --- Passwort-Hashing ---
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Überprüft, ob ein Klartext-Passwort mit einem Hash übereinstimmt."""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """Erstellt einen sicheren Hash aus einem Passwort."""
    return pwd_context.hash(password)

# --- JWT Token Erstellung ---
def create_access_token(data: dict) -> str:
    """Erstellt ein neues JWT Access Token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# --- Nutzer-Verifizierung & Abhängigkeit ---
async def get_current_user(token: str = Depends(oauth2_scheme)) -> UserProfile:
    """
    Diese Funktion ist eine FastAPI-Abhängigkeit.
    Sie wird bei jedem geschützten Endpunkt ausgeführt.
    Sie entschlüsselt das Token, validiert es und gibt das Nutzerprofil zurück.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        token_data = TokenData(user_id=user_id)
    except JWTError:
        raise credentials_exception
    
    # Hole das Nutzerprofil aus der Datenbank
    user_data = firebase_service.get_document("users", token_data.user_id)
    if user_data is None:
        raise credentials_exception
        
    # Entferne das Passwort-Feld, bevor das Profil zurückgegeben wird
    if "hashed_password" in user_data:
        del user_data["hashed_password"]
        
    return UserProfile(**user_data)
