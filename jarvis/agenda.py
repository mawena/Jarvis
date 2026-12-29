"""Lecture des agendas : adresse iCal secrète (Google Agenda, iCloud, Outlook) ou CalDAV."""
import asyncio
import datetime as dt
import time

import aiohttp

from .caldav import CalDAV
from .erreurs import AgendaErreur

TAILLE = 8 << 20
FRAICHEUR = 300          # secondes pendant lesquelles un agenda téléchargé resservira
MAX = 40


async def telecharger(url):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s, \
                s.get(url, allow_redirects=False) as r:
            if r.status != 200:
                raise AgendaErreur(f"Agenda refusé (code {r.status}) : adresse à vérifier.")
            brut = bytearray()
            async for bloc in r.content.iter_chunked(1 << 16):
                brut += bloc
                if len(brut) > TAILLE:
                    raise AgendaErreur("Agenda trop volumineux.")
    except (aiohttp.ClientError, TimeoutError):      # l'erreur d'origine contient l'adresse secrète
        raise AgendaErreur("Agenda injoignable.") from None
    if not brut.lstrip().startswith(b"BEGIN:VCALENDAR"):
        raise AgendaErreur("Cette adresse ne renvoie pas un agenda iCal.")
    return bytes(brut)


def evenements(ical, debut, fin, fuseau):
    """Événements entre deux instants, répétitions comprises, à l'heure de `fuseau`."""
    import icalendar
    import recurring_ical_events
    try:
        trouves = recurring_ical_events.of(icalendar.Calendar.from_ical(ical)).between(debut, fin)
    except Exception as e:                           # agenda d'un tiers : format jamais garanti
        raise AgendaErreur(f"Agenda illisible ({type(e).__name__}).") from None
    sortie = []
    for e in trouves:
        if str(e.get("STATUS", "")).upper() == "CANCELLED":
            continue
        d = e["DTSTART"].dt
        f = e["DTEND"].dt if "DTEND" in e else d
        jour = not isinstance(d, dt.datetime)
        if not jour:
            d, f = (x.astimezone(fuseau) if x.tzinfo else x.replace(tzinfo=fuseau) for x in (d, f))
        ev = {"titre": str(e.get("SUMMARY", "Sans titre"))[:200],
              "debut": d.isoformat() if jour else d.strftime("%Y-%m-%d %H:%M"),
              "fin": (f - dt.timedelta(days=1) if f > d else d).isoformat() if jour
              else f.strftime("%Y-%m-%d %H:%M")}
        if jour:
            ev["journee_entiere"] = True
        if e.get("LOCATION"):
            ev["lieu"] = str(e["LOCATION"])[:200]
        sortie.append(ev)
    return sortie


class Agenda:
    def __init__(self, telecharger=telecharger, horloge=time.monotonic, caldav=None):
        self.telecharger, self.horloge, self.cache = telecharger, horloge, {}
        self.caldav = caldav or CalDAV()

    async def entre(self, compte, debut, fin, fuseau):
        if "mdp" in compte:                          # CalDAV : toujours à jour, la réponse est déjà courte
            objets = await self.caldav.entre(compte, debut, fin)
            return await asyncio.to_thread(lambda: [e for _, _, ical in objets
                                                    for e in evenements(ical, debut, fin, fuseau)])
        a, ical = self.cache.get(compte["id"], (None, b""))
        if a is None or self.horloge() - a > FRAICHEUR:
            ical = await self.telecharger(compte["url"])
            self.cache[compte["id"]] = (self.horloge(), ical)
        return await asyncio.to_thread(evenements, ical, debut, fin, fuseau)
