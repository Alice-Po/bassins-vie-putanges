"""Étape 1 — Adresses de la commune et leur commune déléguée.

Lit la BAN départementale, garde les adresses de CODE_COMMUNE, complète la
commune déléguée manquante par ses voisines (repli : CHEF_LIEU), dédoublonne
par position et écrit resultats/adresses.csv.
"""
import pandas as pd
from scipy.spatial import cKDTree

from config import CHEF_LIEU, CODE_COMMUNE, FICHIER_ADRESSES, FICHIER_BAN, NOM_COMMUNE

COLONNES = ["id", "numero", "rep", "nom_voie", "code_postal", "code_insee",
            "code_insee_ancienne_commune", "nom_ancienne_commune",
            "x", "y", "lon", "lat", "type_position"]

ban = pd.read_csv(FICHIER_BAN, sep=";", dtype=str, usecols=COLONNES)
adr = ban[ban["code_insee"] == CODE_COMMUNE].copy()
if adr.empty:
    raise SystemExit(f"Aucune adresse pour le code commune {CODE_COMMUNE} : "
                     f"vérifier {FICHIER_BAN.name} et CODE_COMMUNE dans config.py.")
print(f"{NOM_COMMUNE} ({CODE_COMMUNE}) : {len(adr)} adresses dans la BAN")

for c in ["x", "y", "lon", "lat"]:
    adr[c] = adr[c].astype(float)

# 2. Commune déléguée manquante : vote des 5 adresses renseignées les plus
#    proches (coordonnées Lambert 93, en mètres). Si elles sont toutes à plus de
#    DIST_MAX m, on se rabat sur CHEF_LIEU.
#    (Contrôle de 2026-12 : les 7 adresses sans ancienne commune se trouvaient à
#    ~30 m d'adresses de La Fresnaye-au-Sauvage, La Forêt-Auvray ou Rabodanges,
#    pas au chef-lieu : l'attribution systématique au chef-lieu les aurait mal
#    classées.)
VOISINS, DIST_MAX = 5, 300
manque = adr["nom_ancienne_commune"].isna() | (adr["nom_ancienne_commune"].str.strip() == "")
if manque.any():
    ref = adr[~manque]
    arbre = cKDTree(ref[["x", "y"]].to_numpy())
    dist, idx = arbre.query(adr.loc[manque, ["x", "y"]].to_numpy(), k=VOISINS)
    print(f"  sans commune déléguée : {manque.sum()}")
    for lig, d, i in zip(adr.index[manque], dist, idx):
        proches = ref.iloc[i[d <= DIST_MAX]]
        if proches.empty:
            code, nom, motif = *CHEF_LIEU, "aucune voisine à moins de 300 m -> chef-lieu"
        else:
            code, nom = proches.groupby(["code_insee_ancienne_commune",
                                         "nom_ancienne_commune"]).size().idxmax()
            motif = f"voisine la plus proche à {d[0]:.0f} m"
        adr.loc[lig, ["code_insee_ancienne_commune", "nom_ancienne_commune"]] = [code, nom]
        print(f"    {adr.at[lig, 'numero']:>5} {adr.at[lig, 'nom_voie']:<28} -> {nom} ({motif})")

# 3. Une adresse par position
avant = len(adr)
adr = adr.drop_duplicates(subset=["lon", "lat"]).reset_index(drop=True)
print(f"  doublons de position retirés : {avant - len(adr)}")

# 4. Écriture
adr = adr.rename(columns={"code_insee_ancienne_commune": "code_deleguee",
                          "nom_ancienne_commune": "commune_deleguee"})
adr = adr[["id", "numero", "rep", "nom_voie", "code_postal",
           "code_deleguee", "commune_deleguee",
           "x", "y", "lon", "lat", "type_position"]]
adr.to_csv(FICHIER_ADRESSES, index=False)

compte = adr.groupby("commune_deleguee").size().sort_values(ascending=False)
print("\nAdresses par commune déléguée :")
for nom, n in compte.items():
    print(f"  {nom:<28} {n:>5}")
print(f"  {'TOTAL':<28} {len(adr):>5}  ({compte.size} communes déléguées)")
print(f"\nÉcrit : {FICHIER_ADRESSES}")
