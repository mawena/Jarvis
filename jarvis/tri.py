"""Tri des messages non lus : ceux qui méritent l'attention, et combien sont écartés.

Le premier tri se fait ici, par des règles simples : l'annonce du matin n'a besoin d'aucun service
extérieur. À la voix, le modèle peut encore en écarter.
"""
import re

from .noms import sans_accent

SEUIL = 2
AUTOMATE = re.compile(r"no-?reply|ne-?pas-?repondre|do-?not-?reply|notification|newsletter|mailer|marketing|promo|"
                      r"\bnews@|\binfos?@|\bhello@|\bbounce", re.I)
PRESSE = re.compile(r"\b(urgent|urgence|important|aujourd'?hui|ce soir|demain|rappel|relance|echeance|expire|delai|impaye|"
                    r"facture|paiement|virement|contrat|devis|signature|signer|entretien|convocation|rendez-vous|rdv|reunion|"
                    r"annule|reporte|livraison|colis|hopital|accident|appelle|rappelle|reponds|besoin|deadline|invoice|"
                    r"payment|meeting|overdue|asap)\b")
SECURITE = re.compile(r"\b(alerte de securite|connexion suspecte|nouvelle connexion|security alert|suspicious|compte (suspendu|bloque))\b")
BANAL = re.compile(r"(ok+|d'?accord|merci( beaucoup)?|oui|non|super|cool|parfait|top|lol|mdr|haha\w*|bonne (nuit|journee|soiree)|"
                   r"bonjour|salut|cc|coucou|bjr|slt|\W)*")


def noter_courriel(m):
    sujet, de = sans_accent(m["sujet"]), m["de"]
    note = (0 if AUTOMATE.search(de) else 2) + (2 if PRESSE.search(sujet) else 0)
    return note + (2 if SECURITE.search(sujet) else 0) + ("?" in sujet)


def noter_fil(f, nom=""):
    textes = [sans_accent(m["texte"]) for m in f["messages"]]
    tout = "\n".join(textes)
    if all(BANAL.fullmatch(t) for t in textes):
        return 0
    note = (0 if f["groupe"] else 2) + (1 if PRESSE.search(tout) else 0) + ("?" in tout)
    return note + (2 if f["groupe"] and nom and re.search(rf"\b{re.escape(sans_accent(nom))}\b", tout) else 0)


def trier(boites, fils, nom=""):
    """`boites` : résultats de `courriel.recents` ; `fils` : conversations non lues du téléphone."""
    retenus, ecartes = [], {"lettres_d_information": sum(b["listes"] for b in boites), "courriels_automatiques": 0,
                            "messages_de_groupe": 0, "messages_sans_suite": 0}
    total = sum(b["total"] + b["listes"] for b in boites)
    for b in boites:
        for m in b["messages"]:
            note = noter_courriel(m)
            if note >= SEUIL:
                retenus.append((note, {"par": "courriel", "boite": b.get("boite", ""), **m}))
            else:
                ecartes["courriels_automatiques"] += 1
    for f in fils:
        total += len(f["messages"])
        note = noter_fil(f, nom)
        if note >= SEUIL:
            retenus.append((note, {"par": f["appli"], "de": f["nom"], **({"groupe": True} if f["groupe"] else {}),
                                   "messages": [({"de": m["de"]} if f["groupe"] else {}) | {"texte": m["texte"][:300]}
                                                for m in f["messages"][-5:]]}))
        else:
            ecartes["messages_de_groupe" if f["groupe"] else "messages_sans_suite"] += len(f["messages"])
    retenus.sort(key=lambda x: -x[0])                  # à note égale, l'ordre reçu : le plus récent d'abord
    return {"non_lus": total, "a_lire": len(retenus), "messages": [m for _, m in retenus],
            "ecartes": {k: n for k, n in ecartes.items() if n}}
