"""Identités simulées : un jeton par utilisateur, envoyé dans l'en-tête Authorization: Bearer <jeton>."""
JETONS = {"alice": "tok-alice", "bob": "tok-bob"}


def utilisateur_du_jeton(autorisation: str | None) -> str:
    """Retourne l'utilisateur correspondant à l'en-tête, ou lève PermissionError."""
    jeton = (autorisation or "").removeprefix("Bearer ").strip()
    for utilisateur, attendu in JETONS.items():
        if jeton == attendu:
            return utilisateur
    raise PermissionError("Utilisateur non authentifié")
