class AgendaErreur(RuntimeError):
    """Agenda refusé, injoignable ou illisible ; le texte ne contient jamais l'adresse secrète."""


class ActionErreur(ValueError):
    """Demande impossible : le texte est rendu au modèle, qui l'explique à l'utilisateur."""
