"""Étape 7 — Effet de masse des villes : modèle gravitaire de Huff.

Le calcul des étapes 1 à 6 retient l'équipement le plus proche. Ici, chaque
adresse partage sa fréquentation entre plusieurs pôles, selon leur taille et
le temps de trajet :

    P(i, j) = (A_j^alpha / t_ij^beta) / somme_k (A_k^alpha / t_ik^beta)

Deux temps :
  python 07_emprise.py candidats   liste les pôles candidats (critères dans
                                   config_emprise.py) -> resultats/poles_candidats.csv
                                   et propose data/poles.csv s'il n'existe pas ;
  python 07_emprise.py             calcule le modèle avec les pôles de data/poles.csv.

N'écrit que des fichiers nouveaux : aucune sortie des étapes 1 à 6 n'est modifiée.
"""
import importlib
import json
import sys
import time

import numpy as np
import pandas as pd
import requests

from config import CODE_COMMUNE, DATA, FICHIER_ADRESSES, FICHIER_BPE
from config_emprise import (DEPARTEMENTS_CANDIDATS, FICHIER_CANDIDATS, FICHIER_GAMMES,
                            FICHIER_POLES_CONFIG, POLES_DEPART, PRESELECTION_KM,
                            SEUIL_POPULATION, SEUIL_TYPES_INTERMEDIAIRES, TEMPS_MAX_MIN)

osrm = importlib.import_module("03_osrm_matrice")   # fonctions d'appel OSRM du dépôt


# --- Données communes ---------------------------------------------------------------
def communes_geo(essais=5):
    """Nom, centre et population des communes (geo.api.gouv.fr), avec cache."""
    cache_f = DATA / "communes_geo.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    for dep in DEPARTEMENTS_CANDIDATS:
        for essai in range(1, essais + 1):
            try:
                r = requests.get(f"https://geo.api.gouv.fr/departements/{dep}/communes",
                                 params={"fields": "nom,code,centre,population"}, timeout=30)
                r.raise_for_status()
                for c in r.json():
                    cache[c["code"]] = {"nom": c["nom"], "population": c.get("population"),
                                        "lon": c["centre"]["coordinates"][0],
                                        "lat": c["centre"]["coordinates"][1]}
                break
            except requests.RequestException as e:
                if essai == essais:
                    print(f"  geo.api.gouv.fr injoignable pour le {dep} ({type(e).__name__}) :"
                          f" données du cache")
                time.sleep(3 * essai)
    cache_f.write_text(json.dumps(cache, ensure_ascii=False, indent=0, sort_keys=True))
    df = pd.DataFrame.from_dict(cache, orient="index")
    df.index.name = "depcom"
    return df.reset_index()


def gammes():
    g = pd.read_excel(FICHIER_GAMMES, sheet_name=0, header=4, dtype=str)
    return g[["TYPEQU_REGROUPEMENT", "TYPEQU", "GAMME", "DOM"]]


def bpe_par_commune():
    """Équipements par commune : total par domaine, et nombre de types distincts de
    la gamme intermédiaire (un regroupement Insee compte pour un type)."""
    cache_f = DATA / "bpe_par_commune.csv"
    if cache_f.exists() and cache_f.stat().st_mtime > FICHIER_BPE.stat().st_mtime:
        return pd.read_csv(cache_f, dtype={"depcom": str})
    g = gammes()
    inter = g[g["GAMME"].str.contains("intermédiaire", case=False, na=False)]
    regroup = dict(zip(inter["TYPEQU"], inter["TYPEQU_REGROUPEMENT"]))
    morceaux = []
    for ch in pd.read_csv(FICHIER_BPE, sep=";", usecols=["DEPCOM", "DEP", "DOM", "TYPEQU"],
                          dtype=str, chunksize=200_000):
        morceaux.append(ch[ch["DEP"].isin(DEPARTEMENTS_CANDIDATS)])
    b = pd.concat(morceaux)
    dom = b.pivot_table(index="DEPCOM", columns="DOM", values="TYPEQU", aggfunc="size",
                        fill_value=0)
    dom.columns = [f"equip_{c}" for c in dom.columns]
    b["regroupement"] = b["TYPEQU"].map(regroup)
    ti = b.dropna(subset=["regroupement"]).groupby("DEPCOM")["regroupement"].nunique()
    out = dom.join(ti.rename("types_intermediaires")).fillna(0).astype(int)
    out.index.name = "depcom"
    out = out.reset_index()
    out.to_csv(cache_f, index=False)
    print(f"  gamme intermédiaire : {inter['TYPEQU_REGROUPEMENT'].nunique()} types ;"
          f" comptes par commune -> {cache_f.name}")
    return out


def adresse_mediane(adr):
    """Adresse la plus proche du point médian (longitude, latitude) de la commune."""
    lon, lat = adr["lon"].median(), adr["lat"].median()
    i = ((adr["lon"] - lon) ** 2 + ((adr["lat"] - lat) * 1.5) ** 2).idxmin()
    return adr.loc[i]


def km(lon1, lat1, lon2, lat2):
    r = np.pi / 180
    a = (np.sin((lat2 - lat1) * r / 2) ** 2
         + np.cos(lat1 * r) * np.cos(lat2 * r) * np.sin((lon2 - lon1) * r / 2) ** 2)
    return 2 * 6371 * np.arcsin(np.sqrt(a))


# --- 1. Candidats -------------------------------------------------------------------
def candidats():
    adr = pd.read_csv(FICHIER_ADRESSES)
    med = adresse_mediane(adr)
    print(f"Adresse médiane : {med['numero']} {med['nom_voie']} ({med['commune_deleguee']})")
    com = communes_geo().merge(bpe_par_commune(), on="depcom", how="left").fillna(
        {c: 0 for c in ["types_intermediaires"]})
    com["km"] = km(med["lon"], med["lat"], com["lon"], com["lat"])
    com = com[com["km"] <= PRESELECTION_KM].reset_index(drop=True)
    rep = osrm.table(np.array([[med["lon"], med["lat"]]]), com[["lon", "lat"]].to_numpy())
    com["minutes"] = osrm.en_tableau(rep["durations"])[0] / 60
    equip = [c for c in com.columns if c.startswith("equip_")]
    com["equipements"] = com[equip].sum(axis=1)
    proche = com["minutes"] <= TEMPS_MAX_MIN
    crit_ti = com["types_intermediaires"] >= SEUIL_TYPES_INTERMEDIAIRES
    crit_pop = com["population"].fillna(0) >= SEUIL_POPULATION
    com["impose"] = com["depcom"].isin(POLES_DEPART)
    com["critere"] = np.select(
        [com["impose"], proche & crit_ti & crit_pop, proche & crit_ti, proche & crit_pop],
        ["liste de départ", "gamme intermédiaire et population", "gamme intermédiaire",
         "population"], "")
    cand = com[com["critere"] != ""].sort_values("minutes")
    cols = ["depcom", "nom", "minutes", "km", "population", "types_intermediaires",
            "equipements", "equip_A", "equip_B", "equip_D", "equip_F", "critere", "lon", "lat"]
    cand[cols].round({"minutes": 1, "km": 1}).to_csv(FICHIER_CANDIDATS, index=False)
    # Pour information : les communes juste au-delà des seuils.
    pres = com[~com.index.isin(cand.index)
               & (((com["minutes"] <= TEMPS_MAX_MIN + 10) & (crit_ti | crit_pop))
                  | (proche & (com["types_intermediaires"] >= SEUIL_TYPES_INTERMEDIAIRES - 4)))]
    print(f"\nCandidats ({len(cand)}) -> {FICHIER_CANDIDATS.name}")
    print(cand[["nom", "minutes", "population", "types_intermediaires", "equipements",
                "critere"]].round(1).to_string(index=False))
    print("\nJuste au-delà des seuils (non retenus) :")
    print(pres.sort_values("minutes")[["nom", "minutes", "population",
                                       "types_intermediaires", "equipements"]]
          .round(1).to_string(index=False))
    if not FICHIER_POLES_CONFIG.exists():
        prop = cand[["depcom", "nom"]].assign(lon="", lat="", note="")
        prop.to_csv(FICHIER_POLES_CONFIG, index=False)
        print(f"\nProposition écrite dans {FICHIER_POLES_CONFIG} (à valider ; lon/lat "
              "facultatifs pour viser un autre point que le centre de la commune).")


if __name__ == "__main__":
    if sys.argv[1:] == ["candidats"]:
        candidats()
    else:
        raise SystemExit("Calcul du modèle : pas encore écrit (liste des pôles à valider).")
