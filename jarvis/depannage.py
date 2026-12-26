"""Pourquoi un PC ne répond pas : réseau, puis SSH, puis CCS. Le premier maillon cassé est la cause.

Le modèle reçoit une cause écrite ici, jamais le message brut (il contient des adresses) : celui-ci n'est
montré qu'à l'écran.
"""
import asyncio
import re

from . import ccs
from .machines import duree

INSTALLER = "sudo apt update && sudo apt install ccs-desktop"
# début de la panne reconnue → (cause, commande à lancer sur le PC)
CAUSES = (
    (r"Permission denied", "Le PC refuse la clé du serveur.", INSTALLER),
    (r"Host key verification failed|HOST IDENTIFICATION", "Le PC a été réinstallé ou remplacé : son identité a changé. "
     "À vérifier avec Claude avant de l'accepter de nouveau.", ""),
    (r"No module named|ne démarre pas", "CCS ne démarre pas sur ce PC : il lui manque un composant.", INSTALLER),
    (r"n'est pas installé", "CCS n'est pas installé sur ce PC.", INSTALLER),
    (r"à mettre à jour", "CCS est trop ancien sur ce PC.", INSTALLER),
    (r"machine inconnue", "Le PC est sur le réseau, mais n'est pas encore déclaré comme machine à piloter.", INSTALLER),
    (r"timed out|délai|n'a pas répondu", "Le PC répond trop lentement : il est peut-être en veille ou surchargé.", ""),
)


async def port_ouvert(adresse, port=22, delai=5):
    """« ouvert », « ferme » (le PC répond, rien n'écoute) ou « muet »."""
    try:
        async with asyncio.timeout(delai):
            _, w = await asyncio.open_connection(adresse, port)
        w.close()
        return "ouvert"
    except ConnectionRefusedError:
        return "ferme"
    except (OSError, TimeoutError):
        return "muet"


def reconnaitre(message):
    for motif, cause, commande in CAUSES:
        if re.search(motif, message):
            return cause, commande
    return "CCS ne répond pas sur ce PC, pour une raison que je ne reconnais pas.", ""


async def diagnostiquer(m, appeler, heure, essayer=None):
    """`m` : vue de `machines`. Renvoie {"cause", "commande", "etapes", "detail"} ; cause vide : tout marche."""
    etapes = []

    def fini(cause, commande="", detail=""):
        return {"cause": cause, "commande": commande, "etapes": etapes, "detail": detail}
    if m["ici"]:
        return fini("")
    if not m["en_ligne"]:
        etapes.append("réseau maillé : absent")
        vu = f" Vu {duree(heure - m['vu'])}." if m["vu"] else ""
        return fini("Le PC est éteint, en veille, sans internet, ou sa liaison au réseau est coupée." + vu,
                    "sudo systemctl restart tailscaled")
    etapes.append("réseau maillé : relié")
    if m["type"] not in ("Linux", "Mac", "Windows"):
        return fini("")
    port = await (essayer or port_ouvert)(m["adresse"])
    etapes.append(f"SSH : {'ouvert' if port == 'ouvert' else 'fermé' if port == 'ferme' else 'aucune réponse'}")
    if port == "ferme":
        return fini("Le serveur SSH n'est pas installé ou ne tourne pas sur ce PC.", INSTALLER)
    if port == "muet":
        return fini("Le PC est en ligne, mais son accès SSH ne répond pas : pare-feu, ou PC en veille.",
                    "sudo ufw allow in on tailscale0 to any port 22 proto tcp")
    try:
        connues = (await appeler("machines.list")).get("machines") or []
        ident = next((x["id"] for x in connues if m["nom"] in (x.get("mesh"), x["id"])), None)
        if ident is None:
            raise ccs.CcsErreur("machine inconnue")
        await appeler("machines.journal", machine=ident, limit=1)
    except ccs.CcsErreur as e:
        etapes.append("CCS : en panne")
        return fini(*reconnaitre(str(e)), detail=str(e))
    etapes.append("CCS : répond")
    return fini("")
