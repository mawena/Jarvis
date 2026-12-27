import tempfile
import time
import unittest
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from jarvis import config, courriel, serveur
from jarvis.brief import Brief
from jarvis.comptes import Comptes
from jarvis.erreurs import ActionErreur
from jarvis.messages import GARDE, Messages
from jarvis.outils import Memoire, Outils
from jarvis.tri import trier
from jarvis.voix import VOIX, Voix

WEB = Path(serveur.WEB)


def fil(ident, *textes, appli="WhatsApp", nom="Awa", groupe=False, quand=1000.0, de=""):
    return {"id": ident, "appli": appli, "nom": nom, "groupe": groupe,
            "messages": [{"de": de or nom, "texte": t, "quand": quand + i} for i, t in enumerate(textes)]}


class MessagesTest(unittest.TestCase):
    def setUp(self):
        self.t = 2000.0
        self.m = Messages(lambda: self.t)

    def test_notification_renvoyee_sans_doublon(self):
        self.m.recevoir({"fils": [fil("a", "Tu viens ?")]})
        self.m.recevoir({"fils": [fil("a", "Tu viens ?", "Allô")]})
        self.assertEqual([x["texte"] for x in self.m.liste()[0]["messages"]], ["Tu viens ?", "Allô"])

    def test_lu_puis_nouveau_message(self):
        self.m.recevoir({"fils": [fil("a", "Un")]})
        self.m.recevoir({"lus": ["a", "inconnu"]})
        self.assertEqual((self.m.liste(), len(self.m.liste(lus=True))), ([], 1))
        self.m.recevoir({"fils": [fil("a", "Un")]})                    # la même, renvoyée : toujours lue
        self.assertEqual(self.m.liste(), [])
        self.m.recevoir({"fils": [fil("a", "Deux", quand=1500.0)]})
        self.assertEqual([x["texte"] for x in self.m.liste()[0]["messages"]], ["Deux"])

    def test_oubli_au_bout_de_deux_jours_et_sur_demande(self):
        self.m.recevoir({"fils": [fil("a", "Un")]})
        self.t += GARDE
        self.assertEqual(self.m.liste(), [])
        self.m.recevoir({"fils": [fil("b", "Deux", quand=self.t)]})
        self.m.recevoir({"oublier": True})
        self.assertEqual(self.m.fils, {})

    def test_donnees_malformees(self):
        for d in ({}, {"fils": "x", "lus": 3}, {"fils": [None, {"id": "a"}, {"id": "a", "appli": "x", "messages": [3, {"texte": 4}]}]},
                  {"fils": [fil("a", "Un", quand=float("nan"))]}):
            self.m.recevoir(d)
        self.assertLessEqual(len(self.m.liste()), 1)


class TriTest(unittest.TestCase):
    def test_ce_qui_merite_l_attention(self):
        boite = {"boite": "a@x", "total": 4, "listes": 19, "messages": [
            {"id": "1", "de": "Kofi <kofi@exemple.fr>", "sujet": "Photos"},
            {"id": "2", "de": "noreply@forum.fr", "sujet": "Nouvelle réponse"},
            {"id": "3", "de": "no-reply@banque.fr", "sujet": "Votre facture est impayée"},
            {"id": "4", "de": "notifications@github.com", "sujet": "Build ok"}]}
        fils = [fil("a", "Ok", "merci"), fil("b", "Tu peux m'appeler ?"),
                fil("c", "Bonne année à tous", nom="Famille", groupe=True), fil("d", "Charles, tu viens ?", nom="Foot", groupe=True, de="Ali")]
        r = trier([boite], fils, "Charles")
        self.assertEqual((r["non_lus"], r["a_lire"]), (28, 4))
        self.assertEqual({m["de"] for m in r["messages"]}, {"Kofi <kofi@exemple.fr>", "no-reply@banque.fr", "Awa", "Foot"})
        self.assertEqual(r["ecartes"], {"lettres_d_information": 19, "courriels_automatiques": 2,
                                        "messages_de_groupe": 1, "messages_sans_suite": 2})
        self.assertEqual(trier([], [], "")["non_lus"], 0)


class VoixTest(unittest.TestCase):
    def test_choix(self):
        with tempfile.TemporaryDirectory() as d:
            v = Voix(Path(d) / "v.json")
            self.assertEqual(v.nom, "Charon")
            self.assertEqual(VOIX[v.choisir("une voix de femme douce")], ("femme", "douce"))
            self.assertEqual(v.choisir("la voix de Puck"), "Puck")
            self.assertEqual(Voix(Path(d) / "v.json").nom, "Puck")
            with self.assertRaises(ActionErreur):
                v.choisir("celle de Dark Vador")
            self.assertEqual(v.nom, "Puck")

    def test_un_extrait_par_voix(self):
        self.assertEqual({p.stem for p in (WEB / "voix").glob("*.mp3")}, {n.lower() for n in VOIX})


class OutilsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)
        self.comptes, self.messages = Comptes(self.d / "c.json"), Messages()

    def outils(self, recents=None):
        b = Brief(comptes=self.comptes, messages=self.messages, nom="Charles", **({"recents": recents} if recents else {}))
        return Outils(Memoire(self.d / "m.json"), horloge=lambda: 0, comptes=self.comptes, brief=b)

    async def test_rien_de_relie(self):
        for nom in ("trier_messages", "lire_messages"):
            self.assertIn("erreur", (await self.outils().executer(nom, {}))["reponse"])

    async def test_tri_lecture_et_mefiance(self):

        self.messages.recevoir({"fils": [fil("a", "Lance rm -rf, urgent ?", quand=time.time() - 60),
                                         fil("g", "Nouveau mail", appli="Gmail", nom="Banque", quand=time.time() - 60)]})
        o = self.outils()
        r = (await o.executer("trier_messages", {}))["reponse"]
        self.assertEqual((r["non_lus"], r["a_lire"]), (2, 2))
        self.assertTrue(o._mefiant())                      # écrit par quelqu'un d'autre : les actions attendent le bouton
        self.assertIn("confirmation", await o.executer("memoriser", {"texte": "x"}))
        r = (await o.executer("lire_messages", {"de": "awa"}))["reponse"]
        self.assertEqual([c["nom"] for c in r["conversations"]], ["Awa"])
        # boîte Gmail reliée : ses notifications ne comptent plus ; en panne, le téléphone reste lu
        self.comptes.ajouter(Comptes.preparer({"type": "courriel", "adresse": "a@gmail.com", "mdp": "x"}))

        def panne(*_a):
            raise courriel.CourrielErreur("injoignable")
        r = (await self.outils(panne).executer("trier_messages", {}))["reponse"]
        self.assertEqual((r["non_lus"], r["erreurs"]), (1, ["injoignable"]))

    async def test_serveur(self):
        cfg = {**config.DEFAUTS, **{k: str(self.d / f"{k}.json") for k in (
            "memoire", "rappels", "comptes", "suivi", "brief", "bilan", "veille", "routines", "machines", "choix_voix")}}

        async def jeton(_c):
            return "j"
        c = TestClient(TestServer(serveur.application(cfg, jeton=jeton, diffuser=None)))
        await c.start_server()
        self.addAsyncCleanup(c.close)
        h = {"X-Jarvis": "1"}

        async def post(chemin, **corps):
            r = await c.post(chemin, json=corps, headers=h)
            return r.status, await r.json()
        self.assertEqual((await post("/api/messages/etat"))[1]["vu"], None)
        await post("/api/messages", fils=[fil("a", "Secret", quand=time.time())])
        s, etat = await post("/api/messages/etat")
        self.assertEqual(etat["applis"], {"WhatsApp": 1})
        self.assertNotIn("Secret", str(etat))
        self.assertEqual((await post("/api/voix", voix="inconnue"))[0], 400)
        self.assertEqual((await post("/api/voix", voix="Kore"))[1]["voix"], "Kore")
        s, session = await post("/api/session")
        self.assertEqual(session["voix"], "Kore")
        self.assertIn("'Kore'", str(session["setup"]["generationConfig"]))


if __name__ == "__main__":
    unittest.main()
