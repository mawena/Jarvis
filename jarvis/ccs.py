"""Appels au pont CCS de cette machine (sessions, machines, travaux) et suivi de ses événements."""
import sys

DOSSIER_CCS = "/usr/lib/ccs"          # code installé par les paquets de CCS


class CcsErreur(RuntimeError):
    pass


class Lien:
    """Connexion au pont ; `sur_evenement(nom, données)` et `sur_fin()` sont facultatifs."""

    def __init__(self, sur_evenement=None, sur_fin=None):
        self.sur_evenement, self.sur_fin = sur_evenement, sur_fin
        self.client = self.erreur_rpc = None

    async def ouvrir(self):
        if DOSSIER_CCS not in sys.path:
            sys.path.append(DOSSIER_CCS)
        try:
            from ccs_app import audio
            from ccs_app.remote.client import BridgeClient
            from ccs_app.server import rpc
        except ImportError:
            raise CcsErreur("CCS n'est pas installé sur ce serveur.") from None
        self.erreur_rpc = rpc.RpcError
        try:
            self.client = BridgeClient(audio.server_transport(), retry_delays=())
            self.client.on_event = self.sur_evenement
            if self.sur_fin:
                self.client.on_state = lambda etat: etat == "offline" and self.sur_fin()
            await self.client.connect()
        except (audio.AudioError, ConnectionError, OSError) as e:
            raise CcsErreur(f"Pont CCS injoignable : {e}") from None
        return self

    async def appeler(self, methode, **params):
        try:
            return await self.client.call(methode, **params)
        except self.erreur_rpc as e:
            raise CcsErreur(e.message) from None
        except (ConnectionError, OSError, TimeoutError) as e:
            raise CcsErreur(f"Pont CCS injoignable : {e}") from None

    async def fermer(self):
        if self.client is not None:
            await self.client.close()


async def appeler(methode, **params):
    lien = await Lien().ouvrir()
    try:
        return await lien.appeler(methode, **params)
    finally:
        await lien.fermer()
