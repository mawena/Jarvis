"""Veille : sites en panne, certificats qui expirent, disque presque plein, quota de Claude presque épuisé.

Les sites sont ceux que nginx sert ici sous `mawena.cloud` : rien à déclarer. Un site n'est surveillé
qu'après avoir répondu une fois (un vieux site éteint n'est pas une panne) et n'est dit en panne qu'après
deux échecs de suite. Rien n'est annoncé la nuit : au matin, seul ce qui est encore vrai l'est.
"""
import asyncio
import datetime as dt
import logging
import re
import shutil
import ssl
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from . import ccs, fichier
from .guet import JOUR

log = logging.getLogger("jarvis.veille")
PERIODE = 300
DELAI = 15
ECHECS = 2
CERTIFICAT = 14                      # jours restants
DISQUE, DISQUE_OK = 90, 87           # % ; il faut redescendre pour être annoncé de nouveau
QUOTA = (85, 95)
SUJETS = ("sites", "disque", "quota")
FENETRES = {"session": "de la session de cinq heures", "week": "de la semaine"}


def sites_nginx(dossier="/etc/nginx/sites-enabled", domaine=".mawena.cloud"):
    """Noms servis en HTTPS par nginx sous `domaine` (fichiers illisibles ignorés)."""
    noms = set()
    for f in sorted(Path(dossier).glob("*")) if Path(dossier).is_dir() else ():
        try:
            texte = re.sub(r"#.*", "", f.read_text(errors="replace"))
        except OSError:
            continue
        if re.search(r"listen[^;]*\b443\b", texte):
            for ligne in re.findall(r"\bserver_name\s+([^;]+);", texte):
                noms |= {n for n in ligne.split() if n.endswith(domaine) and re.fullmatch(r"[a-z0-9.-]+", n)}
    return sorted(noms)


async def essayer(hote):
    """{"ok", "raison", "jours"} : réponse HTTP du site et jours restants de son certificat."""
    ecrire = None
    try:
        async with asyncio.timeout(DELAI):
            lire, ecrire = await asyncio.open_connection(hote, 443, ssl=ssl.create_default_context())
            fin = ssl.cert_time_to_seconds(ecrire.get_extra_info("peercert")["notAfter"])
            ecrire.write(f"HEAD / HTTP/1.1\r\nHost: {hote}\r\nUser-Agent: Jarvis\r\nConnection: close\r\n\r\n".encode())
            await ecrire.drain()
            m = re.match(rb"HTTP/\S+ (\d{3})", await lire.readline())
        code = int(m[1]) if m else 0
        return {"ok": 0 < code < 500, "raison": "" if 0 < code < 500 else f"erreur {code}" if code else "réponse illisible",
                "jours": int((fin - time.time()) // 86400)}
    except ssl.SSLCertVerificationError as e:
        return {"ok": False, "raison": "certificat expiré" if "expired" in str(e) else "certificat refusé", "jours": None}
    except TimeoutError:
        return {"ok": False, "raison": "aucune réponse", "jours": None}
    except (OSError, ssl.SSLError, ValueError):
        return {"ok": False, "raison": "connexion refusée", "jours": None}
    finally:
        if ecrire is not None:
            ecrire.close()


def disque(chemin="/"):
    d = shutil.disk_usage(chemin)
    return round(d.used * 100 / (d.used + d.free))


class Veille:
    def __init__(self, annonces, chemin=None, appeler=ccs.appeler, fuseau="Africa/Lome", heure=time.time,
                 sites=sites_nginx, ignores=(), essayer=essayer, disque=disque):
        self.annonces, self.appeler, self.heure = annonces, appeler, heure
        self.fuseau, self.ignores = ZoneInfo(fuseau), set(ignores)
        self._sites, self._essayer, self._disque = sites, essayer, disque
        self.chemin = Path(chemin).expanduser() if chemin else None
        g = fichier.lire(self.chemin, {}) if self.chemin else {}
        self.muets = [s for s in g.get("muets") or [] if s in SUJETS]
        # gardé d'un redémarrage à l'autre : ce qui a répondu une fois, et ce qui a déjà été dit
        self.vivants = {s for s in g.get("vivants") or [] if isinstance(s, str)}
        self.dit = {k: v for k, v in (g.get("dit") or {}).items()} if isinstance(g.get("dit"), dict) else {}
        self.echecs, self.sites, self.a = {}, {}, None

    def _garder(self):
        if self.chemin:
            fichier.ecrire(self.chemin, {"muets": self.muets, "vivants": sorted(self.vivants), "dit": self.dit})

    def vue(self):
        return {s: s not in self.muets for s in SUJETS}

    def regler(self, sujet, actif):
        self.muets = [s for s in SUJETS if (s in self.muets if s != sujet else not actif)]
        self._garder()
        return self.vue()

    # ---- mesures ----

    async def lire_sites(self):
        noms = [n for n in await asyncio.to_thread(self._sites) if n not in self.ignores]
        porte = asyncio.Semaphore(6)

        async def un(n):
            async with porte:
                return n, await self._essayer(n)
        self.sites = dict(await asyncio.gather(*(un(n) for n in noms)))
        self.a = self.heure()
        for n, r in self.sites.items():
            if r["ok"]:
                self.vivants.add(n)
            self.echecs[n] = 0 if r["ok"] else self.echecs.get(n, 0) + 1
        self.vivants &= set(noms)
        return self.sites

    async def _dire(self, cle, valeur, titre, texte):
        """Une seule fois tant que `valeur` ne change pas."""
        if self.dit.get(cle) != valeur:
            self.dit[cle] = valeur
            await self.annonces.publier(titre, texte)

    async def _examiner_sites(self, parler):
        await self.lire_sites()
        if not parler:
            return
        pannes, retours = [], []
        for n in sorted(self.vivants):
            r, cle = self.sites[n], f"site {n}"
            if self.echecs[n] >= ECHECS and cle not in self.dit:
                self.dit[cle] = r["raison"]
                pannes.append(f"{n} : {r['raison']}")
            elif r["ok"] and self.dit.pop(cle, None):
                retours.append(n)
            if r["jours"] is not None and r["jours"] < CERTIFICAT:
                await self._dire(f"certificat {n}", True, f"Certificat de {n} bientôt expiré",
                                 f"Il reste {max(r['jours'], 0)} jours. Il aurait dû se renouveler tout seul.")
            elif r["jours"] is not None:
                self.dit.pop(f"certificat {n}", None)
        if pannes:
            await self.annonces.publier("Un site est en panne" if len(pannes) == 1 else f"{len(pannes)} sites en panne",
                                        ", ".join(pannes[:6]) + ".")
        if retours:
            await self.annonces.publier("Site de retour" if len(retours) == 1 else "Sites de retour", ", ".join(retours[:6]) + ".")

    async def _examiner_disque(self):
        p = await asyncio.to_thread(self._disque)
        if p >= DISQUE:
            await self._dire("disque", True, "Disque du serveur presque plein", f"Il est rempli à {p} %.")
        elif p < DISQUE_OK:
            self.dit.pop("disque", None)

    async def _examiner_quota(self):
        try:
            q = await self.appeler("quota.brief")
        except ccs.CcsErreur:
            return
        for nom, dite in FENETRES.items():
            f = q.get(nom) or {}
            p = f.get("percent")
            seuil = max((s for s in QUOTA if isinstance(p, (int, float)) and p >= s), default=0)
            cle = f"quota {nom} {q.get('account')}"
            if not seuil:
                self.dit.pop(cle, None)
            elif seuil > (self.dit.get(cle) or 0):
                self.dit[cle] = seuil
                await self.annonces.publier(
                    f"Quota de Claude à {p:.0f} %",
                    f"Quota {dite}, compte {q.get('account')} : {f.get('reset') or 'réinitialisation inconnue'}. "
                    "Tu peux me demander de changer de compte, ou de garder un travail pour la nuit.")

    async def examiner(self):
        jour = JOUR[0] <= dt.datetime.fromtimestamp(self.heure(), self.fuseau).hour < JOUR[1]
        avant = (dict(self.dit), set(self.vivants))
        if "sites" not in self.muets:
            await self._examiner_sites(jour)
        if jour and "disque" not in self.muets:
            await self._examiner_disque()
        if jour and "quota" not in self.muets:
            await self._examiner_quota()
        if (self.dit, self.vivants) != avant:
            self._garder()

    async def tourner(self):
        await asyncio.sleep(30)                  # le démarrage du serveur d'abord
        while True:
            try:
                await self.examiner()
            except Exception:
                log.exception("veille")
            await asyncio.sleep(60 if any(0 < n < ECHECS for n in self.echecs.values()) else PERIODE)
