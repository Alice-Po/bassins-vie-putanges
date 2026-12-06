"""Paramètres communs à tous les scripts de la chaîne bassins_vie_cd."""
from pathlib import Path

# --- Dossiers ---------------------------------------------------------------
RACINE = Path(__file__).resolve().parent
DATA = RACINE / "data"
OSRM = RACINE / "osrm"
RESULTATS = RACINE / "resultats"
RESULTATS.mkdir(exist_ok=True)

# --- Fichiers d'entrée --------------------------------------------------------
FICHIER_BAN = DATA / "adresses-61.csv.gz"
FICHIER_BPE = DATA / "bpe.csv"
FICHIER_EQUIP_LOCAUX = DATA / "equipements_locaux.csv"

# --- Commune étudiée ----------------------------------------------------------
CODE_COMMUNE = "61339"            # Putanges-le-Lac (commune nouvelle)
NOM_COMMUNE = "Putanges-le-Lac"

# Commune déléguée attribuée aux adresses de la BAN sans « ancienne commune »
# renseignée : (code INSEE de l'ancienne commune, nom tel qu'écrit dans la BAN).
CHEF_LIEU = ("61339", "Putanges-Pont-Écrepin")

# --- Fichiers produits --------------------------------------------------------
FICHIER_ADRESSES = RESULTATS / "adresses.csv"

FICHIER_EQUIPEMENTS = RESULTATS / "equipements.csv"

# --- Étape 2 : équipements ----------------------------------------------------
# Départements lus dans la BPE (Orne + Calvados : Falaise, Condé-en-Normandie).
DEPARTEMENTS = ["14", "61"]

# Codes TYPEQU retenus -> libellé court utilisé dans les tableaux et cartes.
# Vérifiés le 2026-12-05 contre data/nomenclature_bpe/TYPEQU_2025.csv
# (BPE 2025). Attention : B203 « dépôt de pain » n'existe plus en 2025.
TYPES = {
    "B207": "Boulangerie",
    "B202": "Épicerie",
    "B201": "Supérette",
    "B105": "Supermarché",
    "B104": "Hypermarché",
    "B204": "Boucherie",
    "A504": "Restaurant",
    "B316": "Station-service",
    "A206": "Bureau de poste",
    "A207": "Relais poste",
    "A208": "Agence postale",
    "A203": "Banque",
    "A128": "France services",
    "A501": "Coiffure",
    "A301": "Garage",
    "D265": "Médecin généraliste",
    "D281": "Infirmier",
    "D307": "Pharmacie",
    "D279": "Kinésithérapeute",
    "D277": "Dentiste",
    "D502": "Accueil jeune enfant",
    "C107": "École maternelle",
    "C108": "École primaire",
    "C109": "École élémentaire",
    "C201": "Collège",
}
# Types admis uniquement dans la couche locale (absents de la BPE du millésime).
TYPES_LOCAUX = {
    "B203": "Dépôt de pain",
    "MARCHE": "Marché",          # marchés de plein air : absents de la BPE
}

# Rayon : on garde les équipements à moins de RAYON_KM de l'adresse la plus
# proche de la commune (vol d'oiseau).
RAYON_KM = 30

# Équipement « mal géolocalisé » : QUALITE_XY parmi ces valeurs
# (M = mauvaise, _U = indéterminée), ou erreur de position >= 500 m,
# ou position aléatoire dans la commune (QUALITE_GEOLOC = 33).
QUALITE_XY_MAUVAISE = {"M", "_U"}

# Couche locale : distance maximale pour retrouver l'équipement BPE visé
# par une ligne « supprimer » ou « deplacer ».
DIST_LOCALE_KM = 2

# --- Étape 3 : distancier OSRM ------------------------------------------------
OSRM_URL = "http://localhost:5000"
OSRM_PROFIL = "driving"
LOT_ADRESSES = 100        # sources par requête table
LOT_EQUIPEMENTS = 200     # destinations par requête (100 + 200 = 300 points)
FICHIER_DUREES = RESULTATS / "durees_min.npy"        # adresses x équipements
FICHIER_DISTANCES = RESULTATS / "distances_km.npy"
# Distance au-delà de laquelle le recalage d'un point sur le réseau est signalé.
RECALAGE_MAX_M = 500

# --- Étape 4 : besoins du quotidien ---------------------------------------------
# Un besoin = un ou plusieurs codes équivalents (TYPES ou TYPES_LOCAUX) ;
# l'équipement retenu est le plus proche en temps parmi tous les codes.
# BPE 2025 : plus de code « école en RPI » (c'est une variable de l'école),
# d'où C108 (primaire, maternelle + élémentaire) dans les deux besoins écoles.
BESOINS = {
    "Boulangerie":            ["B207", "B203"],
    "Épicerie, supérette":    ["B202", "B201"],
    "Supermarché":            ["B105", "B104"],
    "Boucherie":              ["B204"],
    "Poste":                  ["A206", "A208", "A207"],
    "Banque":                 ["A203"],
    "France services":        ["A128"],
    "Station-service":        ["B316"],
    "Garage":                 ["A301"],
    "Coiffure":               ["A501"],
    "Médecin généraliste":    ["D265"],
    "Infirmier":              ["D281"],
    "Pharmacie":              ["D307"],
    "Kinésithérapeute":       ["D279"],
    "Dentiste":               ["D277"],
    "Accueil jeune enfant":   ["D502"],
    "École maternelle":       ["C107", "C108"],
    "École élémentaire":      ["C109", "C108"],
    "Collège":                ["C201"],
    "Marché":                 ["MARCHE"],   # couche locale uniquement
}

# Familles de besoins : le tableau par famille évite qu'une famille nombreuse
# (la santé : 5 besoins sur 20) pèse à elle seule sur le compte brut.
FAMILLES = {
    "Santé": ["Médecin généraliste", "Infirmier", "Pharmacie", "Kinésithérapeute",
              "Dentiste"],
    "Enfance et école": ["Accueil jeune enfant", "École maternelle", "École élémentaire",
                         "Collège"],
    "Commerces du quotidien": ["Boulangerie", "Épicerie, supérette", "Supermarché",
                               "Boucherie", "Marché", "Station-service", "Garage",
                               "Coiffure"],
    "Services et démarches": ["Poste", "Banque", "France services"],
}

FICHIER_AFFECTATION = RESULTATS / "affectation_adresses.csv"
FICHIER_SYNTHESE = RESULTATS / "synthese_cd_besoin.csv"
FICHIER_TABLEAU = RESULTATS / "tableau_destinations.csv"
FICHIER_FLUX = RESULTATS / "flux_cd.csv"
FICHIER_POLE = RESULTATS / "pole_theorique.csv"
FICHIER_FAMILLES = RESULTATS / "familles_cd.csv"

# --- Étape 5 : restitution ------------------------------------------------------
# Communes toujours rendues visibles : couleur réservée si elles sont
# destination, repère nommé sur la carte et temps de trajet depuis chaque
# commune déléguée (resultats/temps_vers_reperes.csv), même si elles ne sont
# l'équipement le plus proche d'aucune adresse.
COMMUNES_REPERES = ["Flers", "Pont-d'Ouilly", "Argentan"]
