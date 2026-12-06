"""Paramètres de l'étape 7 (effet de masse des villes, modèle de Huff).

Les pôles eux-mêmes sont dans data/poles.csv (un pôle par ligne, coordonnées
facultatives pour viser un autre point que le centre de la commune).
"""
from config import DATA, RESULTATS

# --- Pôles ---------------------------------------------------------------------
FICHIER_POLES_CONFIG = DATA / "poles.csv"
FICHIER_GAMMES = DATA / "nomenclature_bpe" / "BPE_gammes_equipements_2025.xlsx"
# Pôles imposés (code commune -> nom), quel que soit le critère.
POLES_DEPART = {
    "61339": "Putanges-le-Lac",        # le bourg : point de comparaison
    "61063": "Briouze",
    "61169": "Flers",
    "61006": "Argentan",
    "14258": "Falaise",
}
# Critère d'ajout automatique : à moins de TEMPS_MAX_MIN de l'adresse médiane de
# la commune ET (au moins SEUIL_TYPES_INTERMEDIAIRES types de la gamme
# intermédiaire Insee OU population municipale >= SEUIL_POPULATION).
DEPARTEMENTS_CANDIDATS = ["14", "61", "50", "53"]
TEMPS_MAX_MIN = 45
SEUIL_TYPES_INTERMEDIAIRES = 18
SEUIL_POPULATION = 2000
PRESELECTION_KM = 70       # vol d'oiseau, pour limiter la requête OSRM

# --- Modèle -------------------------------------------------------------------
ALPHA = 1.0
BETA = 2.0
BETAS_SENSIBILITE = [1.5, 2.0, 2.5, 3.0]
BETAS_CALIBRATION = [round(0.5 + 0.1 * k, 1) for k in range(46)]   # 0,5 à 5,0
# Plancher de temps : évite une division par ~0 pour une adresse au pied du pôle.
TEMPS_MIN_MIN = 2.0

# Familles du modèle -> domaines BPE. Les écoles et le collège (domaine C) sont
# exclus : la carte scolaire décide, pas la distance ni la masse.
FAMILLES_EMPRISE = {
    "Commerces": ["B"],
    "Santé et action sociale": ["D"],
    "Sports, loisirs, culture": ["F"],
    "Services aux particuliers": ["A"],
}
FAMILLE_DEFAUT = "Commerces"

# Ce que compte chaque famille, affiché sur le site (nombre de sortes d'équipements
# de la BPE 2025 dans le domaine, et exemples tirés de la nomenclature).
FAMILLES_DETAIL = {
    "Commerces": "35 sortes : grandes surfaces (supermarché, hypermarché, bricolage), "
                 "commerces alimentaires (boulangerie, boucherie, épicerie, poissonnerie…), "
                 "commerces non alimentaires (vêtements, chaussures, meubles, optique, "
                 "fleuriste, quincaillerie…) et stations-service.",
    "Santé et action sociale": "82 sortes : hôpitaux, urgences, maternités, maisons de santé ; "
                               "médecins, spécialistes, infirmiers, kinésithérapeutes, "
                               "dentistes ; pharmacies, laboratoires, ambulances ; mais aussi "
                               "accueil des personnes âgées, des jeunes enfants (crèches, "
                               "centres de loisirs) et des personnes handicapées.",
    "Sports, loisirs, culture": "37 sortes : piscines, salles de sport, terrains de grands "
                                "jeux, tennis, centres équestres ; baignades, randonnée ; "
                                "cinémas, bibliothèques, conservatoires, salles de spectacle.",
    "Services aux particuliers": "45 sortes : services publics (mairie, France services, "
                                 "gendarmerie, finances publiques, tribunal…), poste et "
                                 "banques, garages, contrôle technique et auto-écoles, artisans "
                                 "du bâtiment (maçon, plombier, électricien…), coiffure, "
                                 "restaurants, vétérinaires, agences immobilières.",
}

# Entrée de calibration (enquête) : commune_deleguee, pole, part_declaree.
FICHIER_ENQUETE = DATA / "enquete_frequentation.csv"

# --- Sorties --------------------------------------------------------------------
FICHIER_CANDIDATS = RESULTATS / "poles_candidats.csv"
FICHIER_POLES = RESULTATS / "poles.csv"
FICHIER_DUREES_POLES = RESULTATS / "durees_poles_min.npy"
FICHIER_EMPRISE_ADR = RESULTATS / "emprise_adresses.csv"
FICHIER_EMPRISE_CD = RESULTATS / "emprise_cd.csv"
FICHIER_SENSIBILITE = RESULTATS / "emprise_sensibilite.csv"
FICHIER_RATTRAPAGE = RESULTATS / "facteur_rattrapage.csv"
FICHIER_CALIBRATION = RESULTATS / "emprise_calibration.csv"
