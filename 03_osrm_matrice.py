"""Étape 3 — Matrice de temps et de distances routiers avec OSRM local.

Appelle le service table d'OSRM par lots (LOT_ADRESSES x LOT_EQUIPEMENTS) et
écrit deux matrices adresses x équipements, dans l'ordre des lignes de
resultats/adresses.csv et resultats/equipements.csv :
  durees_min.npy   temps de trajet en minutes (NaN = non routable)
  distances_km.npy distances en kilomètres
"""
import time

import numpy as np
import pandas as pd
import requests

from config import (FICHIER_ADRESSES, FICHIER_DISTANCES, FICHIER_DUREES,
                    FICHIER_EQUIPEMENTS, LOT_ADRESSES, LOT_EQUIPEMENTS, OSRM_PROFIL,
                    OSRM_URL, RECALAGE_MAX_M, RESULTATS)

session = requests.Session()
session.trust_env = False      # serveur local : ne pas passer par un proxy


def table(src, dst, essais=3):
    pts = np.vstack([src, dst])
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in pts)
    params = {"sources": ";".join(map(str, range(len(src)))),
              "destinations": ";".join(map(str, range(len(src), len(pts)))),
              "annotations": "duration,distance"}
    url = f"{OSRM_URL}/table/v1/{OSRM_PROFIL}/{coords}"
    for essai in range(1, essais + 1):
        try:
            r = session.get(url, params=params, timeout=120)
            rep = r.json()
            if rep.get("code") == "Ok":
                return rep
            raise RuntimeError(f"OSRM : {rep.get('code')} {rep.get('message', '')}")
        except (requests.RequestException, ValueError) as e:
            if essai == essais:
                raise SystemExit(f"OSRM ne répond pas sur {OSRM_URL} "
                                 f"({type(e).__name__} : {str(e).split(' (Caused')[0][:120]}). "
                                 "Le serveur est-il lancé ? (docker start osrm)")
            time.sleep(2 * essai)


def en_tableau(liste):
    return np.array([[np.nan if v is None else v for v in ligne] for ligne in liste],
                    dtype=float)


def main():
    adr = pd.read_csv(FICHIER_ADRESSES)
    eq = pd.read_csv(FICHIER_EQUIPEMENTS)
    A, E = adr[["lon", "lat"]].to_numpy(), eq[["lon", "lat"]].to_numpy()
    na, ne = len(A), len(E)
    lots_a = range(0, na, LOT_ADRESSES)
    lots_e = range(0, ne, LOT_EQUIPEMENTS)
    total = len(lots_a) * len(lots_e)
    print(f"{na} adresses x {ne} équipements = {na * ne:,} couples, {total} requêtes")

    durees = np.full((na, ne), np.nan, dtype=np.float32)
    dist = np.full((na, ne), np.nan, dtype=np.float32)
    recal_a = np.zeros(na)
    recal_e = np.zeros(ne)
    t0, n = time.time(), 0
    for i in lots_a:
        for j in lots_e:
            rep = table(A[i:i + LOT_ADRESSES], E[j:j + LOT_EQUIPEMENTS])
            bloc = (slice(i, i + LOT_ADRESSES), slice(j, j + LOT_EQUIPEMENTS))
            durees[bloc] = en_tableau(rep["durations"]) / 60
            dist[bloc] = en_tableau(rep["distances"]) / 1000
            recal_a[i:i + LOT_ADRESSES] = [s["distance"] for s in rep["sources"]]
            recal_e[j:j + LOT_EQUIPEMENTS] = [d["distance"] for d in rep["destinations"]]
            n += 1
            if n % 10 == 0 or n == total:
                print(f"  {n}/{total} requêtes ({time.time() - t0:.0f} s)", flush=True)

    np.save(FICHIER_DUREES, durees)
    np.save(FICHIER_DISTANCES, dist)

    non_routables = int(np.isnan(durees).sum())
    print(f"\nÉcrit : {FICHIER_DUREES.name}, {FICHIER_DISTANCES.name} "
          f"(matrice {na} x {ne})")
    print(f"Couples non routables : {non_routables}")
    if non_routables:
        lignes = np.isnan(durees).sum(axis=1)
        cols = np.isnan(durees).sum(axis=0)
        for k in np.argsort(-cols)[:10]:
            if cols[k]:
                print(f"  équipement {eq.at[k, 'type']} {eq.at[k, 'nom']} "
                      f"({eq.at[k, 'commune']}) : {cols[k]} couples")
        for k in np.argsort(-lignes)[:10]:
            if lignes[k]:
                print(f"  adresse {adr.at[k, 'numero']} {adr.at[k, 'nom_voie']} "
                      f"({adr.at[k, 'commune_deleguee']}) : {lignes[k]} couples")

    # Points recalés loin du réseau routier : coordonnées à vérifier.
    loin = pd.concat([
        adr.loc[recal_a > RECALAGE_MAX_M, ["numero", "nom_voie", "commune_deleguee",
                                           "lon", "lat"]]
           .assign(quoi="adresse", recalage_m=recal_a[recal_a > RECALAGE_MAX_M]),
        eq.loc[recal_e > RECALAGE_MAX_M, ["type", "nom", "commune", "lon", "lat"]]
          .assign(quoi="équipement", recalage_m=recal_e[recal_e > RECALAGE_MAX_M]),
    ])
    print(f"Points à plus de {RECALAGE_MAX_M} m du réseau routier : {len(loin)}")
    if len(loin):
        f = RESULTATS / "osrm_recalages.csv"
        loin.round({"recalage_m": 0}).to_csv(f, index=False)
        print(f"  liste : {f}")

    ok = durees[~np.isnan(durees)]
    print(f"\nTemps adresse -> équipement : médiane {np.median(ok):.1f} min, "
          f"max {ok.max():.1f} min")


if __name__ == "__main__":
    main()
