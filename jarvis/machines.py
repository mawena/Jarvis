"""Machines du réseau maillé, en direct : qui est en ligne, par quel chemin, avec quelle charge.

La source est le client `tailscale` de ce serveur (sa socket locale, quelques millisecondes) : il sait
aussitôt qu'un appareil arrive ou part. La charge des autres PC vient de CCS : celle que chacun envoie
au VPS toutes les 20 s (`network.loads`, CCS 2.35.0), sinon celle des machines de calcul (`jarvis.state`).
Elle n'est donnée que pour une machine en ligne. Page fermée, seul le guet (`guet.py`) lit l'état.
"""
import asyncio
import ipaddress
import logging
import os
import time
from datetime import datetime

import aiohttp

from . import ccs

log = logging.getLogger("jarvis.machines")
SOCKET = "/run/tailscale/tailscaled.sock"
PERIODE, REPOS = 2, 10       # secondes entre deux lectures, page ouverte ; après un échec
PAGE = 40                    # une page ouverte redemande la suite au moins toutes les 25 s
CHARGES = 10                 # secondes entre deux lectures des charges
MAILLE = ipaddress.ip_network("100.64.0.0/10")
TYPES = {"linux": "Linux", "windows": "Windows", "macos": "Mac", "ios": "iPhone", "android": "Android"}


class MachinesErreur(RuntimeError):
    pass


async def lire_tailscale(socket=SOCKET):
    try:
        async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(socket),
                                         timeout=aiohttp.ClientTimeout(total=5)) as s, \
                s.get("http://local-tailscaled.sock/localapi/v0/status") as r:
            if r.status != 200:
                raise MachinesErreur(f"Le réseau maillé a répondu une erreur ({r.status}).")
            etat = await r.json(content_type=None)
    except (aiohttp.ClientError, OSError, TimeoutError, ValueError):
        raise MachinesErreur("Le réseau maillé ne répond pas sur ce serveur.") from None
    if etat.get("BackendState") != "Running":
        raise MachinesErreur("Le réseau maillé est arrêté sur ce serveur.")
    return etat


def charge_locale(proc="/proc"):
    """Charge de ce serveur : travail demandé rapporté aux cœurs (plus de 100 % : il fait attendre) et
    mémoire utilisée, en pourcentage."""
    try:
        with open(f"{proc}/meminfo", encoding="utf-8") as f:
            m = {c: int(v.split()[0]) for c, v in (ligne.split(":", 1) for ligne in f)}
        return {"processeur": round(os.getloadavg()[0] * 100 / (os.cpu_count() or 1)),
                "memoire": round(100 - m["MemAvailable"] * 100 / m["MemTotal"])}
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError):
        return {}


def _charge(m):
    if not (m.get("cores") and m.get("mem_total")):
        return {}
    return {"processeur": round((m.get("load") or 0) * 100 / m["cores"]),
            "memoire": round((m.get("mem_used") or 0) * 100 / m["mem_total"])}


def _vu(date):
    try:
        d = datetime.fromisoformat(date)
    except (TypeError, ValueError):
        return None
    return int(d.timestamp()) if d.year > 1 else None


def _liaison(n):
    if not n.get("Active"):
        return ""
    if n.get("CurAddr"):
        try:
            ip = ipaddress.ip_address(n["CurAddr"].rsplit(":", 1)[0].strip("[]"))
        except ValueError:
            return "directe"
        return "réseau local" if ip.is_private and ip not in MAILLE else "directe"
    return "par relais" if n.get("Relay") else ""


def _vue(n, ici, connues, charges):
    nom = (n.get("DNSName") or "").split(".")[0] or n.get("HostName") or "?"
    ccs = connues.get(nom) or {}
    en_ligne = ici or bool(n.get("Online"))
    autre = ccs.get("name") or ""
    return {"nom": nom, "autre_nom": autre if autre != nom else "", "ici": ici, "en_ligne": en_ligne,
            "type": TYPES.get((n.get("OS") or "").lower(), n.get("OS") or ""),
            "adresse": next((i for i in n.get("TailscaleIPs") or [] if ":" not in i), ""),
            "liaison": _liaison(n) if en_ligne and not ici else "",
            "vu": None if en_ligne else _vu(n.get("LastSeen")),
            "charge": {} if not en_ligne else charge_locale() if ici else
            _charge(charges.get(nom) or {}) or (_charge(ccs) if ccs.get("reachable") else {})}


def vues(etat, connues=(), charges=None):
    """Ce serveur d'abord, puis les machines en ligne, puis les autres (les dernières vues avant)."""
    par_nom, charges = {m.get("id"): m for m in connues}, charges or {}
    liste = [_vue(etat["Self"], True, par_nom, charges)] if etat.get("Self") else []
    liste += [_vue(n, False, par_nom, charges) for n in (etat.get("Peer") or {}).values()]
    return sorted(liste, key=lambda m: (not m["ici"], not m["en_ligne"], -(m["vu"] or 0), m["nom"]))


def duree(secondes):
    for taille, un, des in ((86400, "jour", "jours"), (3600, "heure", "heures"), (60, "minute", "minutes")):
        if secondes >= taille:
            n = int(secondes // taille)
            return f"il y a {n} {un if n == 1 else des}"
    return "il y a un instant"


def resume(machines, heure=time.time):
    """Pour le modèle : sans les adresses, qui n'ont pas à sortir d'ici."""
    out = []
    for m in machines:
        c = m["charge"]
        out.append({k: v for k, v in {
            "nom": m["nom"], "autre_nom": m["autre_nom"], "type": m["type"],
            "etat": "en ligne" if m["en_ligne"] else "hors ligne",
            "role": "le serveur, où tourne Jarvis" if m["ici"] else "", "liaison": m["liaison"],
            "derniere_vue": duree(heure() - m["vu"]) if m["vu"] else "",
            "charge": f"{c['processeur']} %" if c else "", "memoire": f"{c['memoire']} %" if c else "",
        }.items() if v})
    return out


class Machines:
    def __init__(self, connues=lambda: (), lire=lire_tailscale, horloge=time.monotonic, periode=PERIODE,
                 charges=None):
        self.lire_charges, self.charges, self.charges_a = charges, {}, None
        self.connues, self.lire, self.horloge, self.periode = connues, lire, horloge, periode
        self.liste, self.panne, self.version = [], "", 0
        self.demandee = -PAGE
        self.reveil, self.neuf = asyncio.Event(), asyncio.Condition()

    async def _relire_charges(self):
        t = self.horloge()
        if self.lire_charges is None or (self.charges_a is not None and t - self.charges_a < CHARGES):
            return
        self.charges_a = t
        try:
            async with asyncio.timeout(3):
                self.charges = await self.lire_charges()
        except (ccs.CcsErreur, TimeoutError):
            self.charges = {}                  # CCS en panne ou trop ancien : la présence suffit

    async def relire(self):
        """Liste à jour ; en cas d'échec, la dernière connue n'est plus montrée comme vraie."""
        await self._relire_charges()
        try:
            liste, panne = vues(await self.lire(), self.connues(), self.charges), ""
        except MachinesErreur as e:
            liste, panne = [], str(e)
        if (liste, panne) != (self.liste, self.panne) or not self.version:
            self.liste, self.panne = liste, panne
            self.version += 1
            async with self.neuf:
                self.neuf.notify_all()
        return liste

    async def apres(self, v, attente=25):
        """État dès qu'il diffère de la version `v`, au plus tard après `attente` secondes."""
        self.demandee = self.horloge()
        self.reveil.set()
        try:
            async with asyncio.timeout(attente), self.neuf:
                await self.neuf.wait_for(lambda: self.version and self.version != v)
        except TimeoutError:
            pass
        self.demandee = self.horloge()
        return {"v": self.version, "machines": self.liste, "panne": self.panne, "heure": int(time.time())}

    async def tourner(self):
        while True:
            self.reveil.clear()
            if self.horloge() - self.demandee >= PAGE:
                await self.reveil.wait()
            try:
                await self.relire()
            except Exception:
                log.exception("machines")
                self.panne = "État des machines illisible."
            await asyncio.sleep(REPOS if self.panne else self.periode)
