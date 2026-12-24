"""Jetons éphémères Gemini : la clé reste ici, le navigateur ne reçoit qu'un jeton à usage unique."""
import datetime as dt
from pathlib import Path

import aiohttp

API = "https://generativelanguage.googleapis.com/v1beta/"


class GeminiErreur(RuntimeError):
    pass


def lire_cle(chemin):
    try:
        cle = Path(chemin).expanduser().read_text().strip()
    except OSError:
        raise GeminiErreur(f"Clé Gemini introuvable ({chemin}).") from None
    if not cle:
        raise GeminiErreur("Clé Gemini vide.")
    return cle


async def jeton(chemin_cle):
    """Jeton à usage unique : à ouvrir dans les 10 minutes, une heure d'échanges."""
    maintenant = dt.datetime.now(dt.timezone.utc)
    corps = {"uses": 1,
             "newSessionExpireTime": (maintenant + dt.timedelta(minutes=10)).isoformat(),
             "expireTime": (maintenant + dt.timedelta(minutes=60)).isoformat()}
    entetes = {"x-goog-api-key": lire_cle(chemin_cle)}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.post(API + "auth_tokens", json=corps, headers=entetes) as r:
                data = await r.json(content_type=None)
                if r.status != 200 or "name" not in (data or {}):
                    # jamais le corps brut : il pourrait reprendre la requête
                    raise GeminiErreur(f"Gemini a refusé le jeton (code {r.status}).")
                return data["name"]
    except (aiohttp.ClientError, TimeoutError, ValueError):
        raise GeminiErreur("Gemini injoignable.") from None
