# CACHE SERVICE (FILE BASED - CLEAN)
# - Nutzt absolute Pfade basierend auf dem aktuellen Arbeitsverzeichnis.
# - Speichert Cache-Daten als JSON-Dateien im Ordner .cache/

import time
import json
import os
import hashlib
import logging
from typing import Any

# Konfiguration
TTL_GEO_COORDS = 60 * 60 * 24 * 30
TTL_GEO_ROUTE = 60 * 60 * 24
TTL_WEATHER = 60 * 60 * 3

BASE_DIR = os.getcwd()
CACHE_DIR = os.path.join(BASE_DIR, ".cache")

if not os.path.exists(CACHE_DIR):
    try:
        os.makedirs(CACHE_DIR)
    except Exception as e:
        logging.error(f"[CacheService] FEHLER beim Erstellen des Ordners: {e}")

class FileCache:
    def _get_filepath(self, key: str) -> str:
        hashed_key = hashlib.md5(key.encode('utf-8')).hexdigest()
        return os.path.join(CACHE_DIR, f"{hashed_key}.json")

    def get(self, key: str) -> Any | None:
        filepath = self._get_filepath(key)
        if not os.path.exists(filepath):
            return None
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if time.time() < data['expiry']:
                logging.info(f"Cache HIT: {key}")
                return data['value']
            else:
                try:
                    os.remove(filepath)
                except:
                    pass
        except Exception as e:
            logging.error(f"[CacheService] Read Error: {e}")
        
        return None

    def set(self, key: str, value: Any, ttl_seconds: int):
        filepath = self._get_filepath(key)
        data = {
            'expiry': time.time() + ttl_seconds,
            'value': value,
            'key_debug': key
        }
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logging.error(f"[CacheService] Write Error: {e}")

cache = FileCache()