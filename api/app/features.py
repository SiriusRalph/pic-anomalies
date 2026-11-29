"""Liste des 52 variables du Tennessee Eastman Process (TEP) et leurs libellés en français.

C'est le "contrat" commun à toute l'équipe : le Membre 1 envoie ces colonnes,
le Membre 2 entraîne son modèle sur ces colonnes, l'API et le dashboard les affichent.
"""

XMEAS = [f"xmeas_{i}" for i in range(1, 42)]   # 41 mesures capteurs
XMV = [f"xmv_{i}" for i in range(1, 12)]       # 11 variables de commande
FEATURES = XMEAS + XMV

LABELS = {
    "xmeas_1": "Débit alimentation A",
    "xmeas_2": "Débit alimentation D",
    "xmeas_3": "Débit alimentation E",
    "xmeas_4": "Débit alimentation A+C",
    "xmeas_5": "Débit de recyclage",
    "xmeas_6": "Débit d'alimentation du réacteur",
    "xmeas_7": "Pression du réacteur",
    "xmeas_8": "Niveau du réacteur",
    "xmeas_9": "Température du réacteur",
    "xmeas_10": "Débit de purge",
    "xmeas_11": "Température du séparateur",
    "xmeas_12": "Niveau du séparateur",
    "xmeas_13": "Pression du séparateur",
    "xmeas_14": "Débit de sortie du séparateur",
    "xmeas_15": "Niveau du stripper",
    "xmeas_16": "Pression du stripper",
    "xmeas_17": "Débit de sortie du stripper",
    "xmeas_18": "Température du stripper",
    "xmeas_19": "Débit de vapeur du stripper",
    "xmeas_20": "Puissance du compresseur",
    "xmeas_21": "Temp. eau de refroidissement réacteur",
    "xmeas_22": "Temp. eau de refroidissement séparateur",
    "xmv_1": "Vanne alimentation D",
    "xmv_2": "Vanne alimentation E",
    "xmv_3": "Vanne alimentation A",
    "xmv_4": "Vanne alimentation A+C",
    "xmv_5": "Vanne de recyclage compresseur",
    "xmv_6": "Vanne de purge",
    "xmv_7": "Débit liquide séparateur",
    "xmv_8": "Débit produit stripper",
    "xmv_9": "Vanne vapeur stripper",
    "xmv_10": "Débit eau refroidissement réacteur",
    "xmv_11": "Débit eau refroidissement condenseur",
}
for i in range(23, 37):
    LABELS[f"xmeas_{i}"] = f"Analyseur composition (alim. réacteur/purge) n°{i}"
for i in range(37, 42):
    LABELS[f"xmeas_{i}"] = f"Analyseur composition produit n°{i}"


def label(feature: str) -> str:
    return LABELS.get(feature, feature)
