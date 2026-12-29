"""Agendas modifiables, par CalDAV (mawena.cloud et iCloud, mot de passe d'application).

Toute écriture est demandée ici après le bouton « Confirmer » seulement (voir `rendezvous.py`).
"""
import datetime as dt
import secrets
import xml.etree.ElementTree as ET
from urllib.parse import quote, urljoin, urlsplit

import aiohttp

from .erreurs import AgendaErreur

D, C = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"
TAILLE = 8 << 20
ENTETE = '<?xml version="1.0" encoding="utf-8"?>'
ESPACES = 'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"'
DEPARTS = {"mawena.cloud": "https://mail.mawena.cloud/SOGo/dav/{}/", "icloud.com": "https://caldav.icloud.com/",
           "me.com": "https://caldav.icloud.com/", "mac.com": "https://caldav.icloud.com/"}


def permise(url):
    """Le mot de passe ne part que chez le fournisseur, même si sa réponse indique une autre adresse."""
    try:
        u = urlsplit(url)
        return (u.scheme == "https" and u.port in (None, 443) and not u.username
                and (u.hostname == "mail.mawena.cloud" or (u.hostname or "").endswith(".icloud.com")))
    except ValueError:
        return False


async def requete(compte, methode, url, corps=None, entetes=None):
    """(code, corps, etag) ; aucune erreur ne montre l'adresse ni le mot de passe."""
    if not permise(url):
        raise AgendaErreur("Adresse d'agenda inattendue.")
    tete = {"Content-Type": "application/xml; charset=utf-8", **(entetes or {})}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20),
                                         auth=aiohttp.BasicAuth(compte["identifiant"], compte["mdp"], "utf-8")) as s, \
                s.request(methode, url, data=corps.encode() if isinstance(corps, str) else corps, headers=tete,
                          allow_redirects=False) as r:
            brut = bytearray()
            async for bloc in r.content.iter_chunked(1 << 16):
                brut += bloc
                if len(brut) > TAILLE:
                    raise AgendaErreur("Agenda trop volumineux.")
            code, etag = r.status, r.headers.get("ETag", "")
    except (aiohttp.ClientError, TimeoutError):
        raise AgendaErreur("Agenda injoignable.") from None
    if code in (401, 403):
        raise AgendaErreur("Agenda refusé : mot de passe d'application à vérifier.")
    if code == 412:
        raise AgendaErreur("Ce rendez-vous vient de changer : redemande.")
    if code >= 300:
        raise AgendaErreur(f"L'agenda a refusé (code {code}).")
    return code, bytes(brut), etag


def _reponses(brut):
    if b"<!DOCTYPE" in brut[:2000]:
        raise AgendaErreur("Réponse d'agenda illisible.")
    try:
        return ET.fromstring(brut).findall(f"{D}response")
    except ET.ParseError:
        raise AgendaErreur("Réponse d'agenda illisible.") from None


class CalDAV:
    def __init__(self, requete=requete):
        self.requete = requete

    async def _proprietes(self, compte, url, noms, profondeur="0"):
        corps = f'{ENTETE}<d:propfind {ESPACES}><d:prop>{noms}</d:prop></d:propfind>'
        _, brut, _ = await self.requete(compte, "PROPFIND", url, corps, {"Depth": profondeur})
        return _reponses(brut)

    async def _lien(self, compte, url, balise, nom):
        for r in await self._proprietes(compte, url, nom):
            h = r.find(f".//{balise}/{D}href")
            if h is not None and h.text:
                return urljoin(url, h.text.strip())
        raise AgendaErreur("Aucun agenda trouvé sur ce compte.")

    async def relier(self, compte, depart, voulu=""):
        """Complète le compte avec l'adresse de l'agenda choisi (le premier, ou celui nommé)."""
        principal = await self._lien(compte, depart, f"{D}current-user-principal", "<d:current-user-principal/>")
        maison = await self._lien(compte, principal, f"{C}calendar-home-set", "<c:calendar-home-set/>")
        trouves = []
        for r in await self._proprietes(compte, maison, "<d:displayname/><d:resourcetype/>"
                                        "<c:supported-calendar-component-set/><d:current-user-privilege-set/>", "1"):
            if r.find(f".//{D}resourcetype/{C}calendar") is None:
                continue
            types = [c.get("name") for c in r.iter(f"{C}comp")]
            droits = r.find(f".//{D}current-user-privilege-set")
            if types and "VEVENT" not in types:
                continue
            if droits is not None and not any(droits.find(f".//{D}{x}") is not None
                                              for x in ("write", "write-content", "bind", "all")):
                continue
            trouves.append((r.findtext(f".//{D}displayname") or "Agenda", urljoin(maison, r.findtext(f"{D}href"))))
        if voulu:
            choix = [x for x in trouves if x[0].casefold() == voulu.casefold()]
            if not choix:
                raise AgendaErreur("Agendas de ce compte : " + (", ".join(n for n, _ in trouves) or "aucun") + ".")
            trouves = choix
        if not trouves:
            raise AgendaErreur("Aucun agenda modifiable sur ce compte.")
        # SOGo range l'agenda principal sous « personal » : à prendre avant un agenda partagé
        nom, url = min(trouves, key=lambda x: not x[1].rstrip("/").endswith(("/personal", "/home")))
        if not permise(url):
            raise AgendaErreur("Adresse d'agenda inattendue.")
        return {**compte, "url": url if url.endswith("/") else url + "/", "calendrier": nom[:60]}

    async def entre(self, compte, debut, fin):
        """[(adresse, etag, iCal)] des rendez-vous de la période, répétitions comprises."""
        d, f = (x.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%SZ") for x in (debut, fin))
        corps = (f'{ENTETE}<c:calendar-query {ESPACES}><d:prop><d:getetag/><c:calendar-data/></d:prop><c:filter>'
                 f'<c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"><c:time-range start="{d}" end="{f}"/>'
                 '</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')
        _, brut, _ = await self.requete(compte, "REPORT", compte["url"], corps, {"Depth": "1"})
        return [(urljoin(compte["url"], r.findtext(f"{D}href") or ""), r.findtext(f".//{D}getetag") or "",
                 (r.findtext(f".//{C}calendar-data") or "").encode())
                for r in _reponses(brut) if r.findtext(f".//{C}calendar-data")]

    async def creer(self, compte, ical, uid):
        await self.requete(compte, "PUT", compte["url"] + quote(uid, safe="") + ".ics", ical,
                           {"Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"})

    async def remplacer(self, compte, url, etag, ical):
        await self._sur(compte, "PUT", url, etag, ical, {"Content-Type": "text/calendar; charset=utf-8"})

    async def supprimer(self, compte, url, etag):
        await self._sur(compte, "DELETE", url, etag, None, {})

    async def _sur(self, compte, methode, url, etag, corps, entetes):
        """Seulement la version montrée à l'écran, et seulement dans l'agenda relié."""
        if not etag or not url.startswith(compte["url"]):
            raise AgendaErreur("Rendez-vous introuvable : redemande.")
        await self.requete(compte, methode, url, corps, {**entetes, "If-Match": etag})


def nouvel_uid():
    return f"jarvis-{secrets.token_hex(12)}"
