"""Appels au pont CCS de cette machine (sessions, machines, travaux)."""


import sys

DOSSIER_CCS = "/usr/lib/ccs"          # code installé par les paquets de CCS


class CcsErreur(RuntimeError):
    pass


async def appeler(methode, **params):
    if DOSSIER_CCS not in sys.path:
        sys.path.append(DOSSIER_CCS)
    try:
        from ccs_app import audio
        from ccs_app.remote.client import BridgeClient
        from ccs_app.server import rpc
    except ImportError:
        raise CcsErreur("CCS n'est pas installé sur ce serveur.") from None
    try:
        client = BridgeClient(audio.server_transport(), retry_delays=())
        await client.connect()
    except (audio.AudioError, ConnectionError, OSError) as e:
        raise CcsErreur(f"Pont CCS injoignable : {e}") from None
    try:
        return await client.call(methode, **params)
    except rpc.RpcError as e:
        raise CcsErreur(e.message) from None
    except (ConnectionError, OSError, TimeoutError) as e:
        raise CcsErreur(f"Pont CCS injoignable : {e}") from None
    finally:
        await client.close()
