"""Bilan du soir : ce que Claude a fini dans la journée, ce qui attend, ce qui vient demain."""
import datetime as dt

from . import ccs
from .brief import Brief, pluriel, tous

MATIN = dt.time(6)


class Bilan(Brief):
    TITRE, HEURE = "Bilan du soir", "20:30"

    async def rassembler(self):
        maintenant = dt.datetime.fromtimestamp(self.horloge(), self.fuseau)
        matin = dt.datetime.combine(maintenant.date(), MATIN, self.fuseau).timestamp()
        demain = dt.datetime.combine(maintenant.date() + dt.timedelta(days=1), dt.time(), self.fuseau)
        fin = demain + dt.timedelta(days=1)
        agendas = self._comptes("agenda")
        rdv, erreurs = await tous(self.agenda.entre(c, demain, fin, self.fuseau) for c in agendas)
        rdv = sorted((e for liste in rdv for e in liste), key=lambda e: e["debut"])
        sessions = self.passerelle.sessions if self.passerelle else []
        r = {"jour": str(maintenant.date()), "rendez_vous_demain": rdv[:20], "nombre_rendez_vous_demain": len(rdv),
             "sessions_terminees": self.suivi.finies(matin) if self.suivi else [],
             "sessions_en_cours": [s["nom"] for s in sessions if s["etat"] == "working"],
             "sessions_en_attente": [s["nom"] for s in sessions if s["etat"] == "waiting"],
             "rappels_demain": [self.rappels.vue(x) for x in self.rappels.liste
                                if demain.timestamp() <= x["quand"] < fin.timestamp()] if self.rappels else [],
             "travaux": await self.travaux(matin), "erreurs": erreurs}
        try:
            q = await self.appeler("quota.brief")
            r["quota_semaine"] = f"{(q.get('week') or {}).get('percent', 0):.0f} %"
        except (ccs.CcsErreur, TypeError, ValueError):
            pass
        return r

    @staticmethod
    def resume(r):
        """L'annonce : nombres et noms de sessions, aucun texte venu d'un agenda."""
        phrases = Brief.sessions_dites(r, "aujourd'hui")
        if r["nombre_rendez_vous_demain"]:
            phrases.append(pluriel(r["nombre_rendez_vous_demain"], "Un rendez-vous demain", "rendez-vous demain"))
        if r["rappels_demain"]:
            phrases.append(pluriel(len(r["rappels_demain"]), "Un rappel demain", "rappels demain"))
        return ". ".join(phrases) + ". Demande-moi le bilan pour le détail." if phrases else ""
