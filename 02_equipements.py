"""Étape 2 — Équipements.

Filtre la BPE (départements et types de config.py), garde les équipements à
moins de RAYON_KM de la commune, nomme les communes, situe chaque équipement de
la commune dans sa commune déléguée (adresse BAN la plus proche), applique la
couche locale data/equipements_locaux.csv et écrit resultats/equipements.csv.
"""
import json
import time

import numpy as np
import pandas as pd
import requests
from pyproj import Transformer
from scipy.spatial import cKDTree

from config import (CODE_COMMUNE, DATA, DEPARTEMENTS, DIST_LOCALE_KM, FICHIER_ADRESSES,
                    FICHIER_BPE, FICHIER_EQUIP_LOCAUX, FICHIER_EQUIPEMENTS,
                    NOM_COMMUNE, QUALITE_XY_MAUVAISE, RAYON_KM, TYPES, TYPES_LOCAUX)

VERS_L93 = Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)
VERS_GPS = Transformer.from_crs("EPSG:2154", "EPSG:4326", always_xy=True)
TOUS_TYPES = {**TYPES, **TYPES_LOCAUX}
COLONNES_LOCALES = ["action", "type", "nom", "commune_insee", "lon", "lat",
                    "source", "date_maj", "commentaire"]


def lire_bpe():
    """1. Lecture par morceaux : départements et types retenus seulement."""
    voulues = ["NOMRS", "CNOMRS", "NUMVOIE", "TYPVOIE", "LIBVOIE", "DEPCOM", "DEP",
               "TYPEQU", "LAMBERT_X", "LAMBERT_Y", "LONGITUDE", "LATITUDE", "EPSG",
               "QUALITE_XY", "QUALITE_GEOLOC", "TR_DIST_PRECISION"]
    entete = pd.read_csv(FICHIER_BPE, sep=";", nrows=0).columns
    manquantes = {"DEP", "DEPCOM", "TYPEQU", "QUALITE_XY"} - set(entete)
    if manquantes:
        raise SystemExit(f"Colonnes absentes de {FICHIER_BPE.name} : {manquantes}")
    usecols = [c for c in voulues if c in entete]
    morceaux = []
    for m in pd.read_csv(FICHIER_BPE, sep=";", dtype=str, usecols=usecols,
                         chunksize=200_000, keep_default_na=False):
        morceaux.append(m[m["DEP"].isin(DEPARTEMENTS) & m["TYPEQU"].isin(TYPES)])
    bpe = pd.concat(morceaux, ignore_index=True)
    print(f"BPE, départements {', '.join(DEPARTEMENTS)} : {len(bpe)} équipements retenus")
    return bpe


def coordonnees(bpe):
    """2. GPS du fichier, sinon conversion depuis le Lambert 93 ; qualité."""
    lon = pd.to_numeric(bpe.get("LONGITUDE"), errors="coerce")
    lat = pd.to_numeric(bpe.get("LATITUDE"), errors="coerce")
    lx = pd.to_numeric(bpe.get("LAMBERT_X"), errors="coerce")
    ly = pd.to_numeric(bpe.get("LAMBERT_Y"), errors="coerce")
    a_convertir = (lon.isna() | lat.isna()) & lx.notna() & ly.notna()
    if a_convertir.any():
        lon[a_convertir], lat[a_convertir] = VERS_GPS.transform(lx[a_convertir].to_numpy(),
                                                                 ly[a_convertir].to_numpy())
        print(f"  coordonnées GPS calculées depuis le Lambert 93 : {a_convertir.sum()}")
    sans = lon.isna() | lat.isna()
    if sans.any():
        print(f"  sans coordonnées, écartés : {sans.sum()}")
    bpe = bpe.assign(lon=lon, lat=lat)[~sans].copy()
    bpe["x"], bpe["y"] = VERS_L93.transform(bpe["lon"].to_numpy(), bpe["lat"].to_numpy())

    bpe["mal_geoloc"] = (bpe["QUALITE_XY"].isin(QUALITE_XY_MAUVAISE)
                         | (bpe.get("TR_DIST_PRECISION", "") == ">= 500")
                         | (bpe.get("QUALITE_GEOLOC", "") == "33"))
    return bpe


def nom_equipement(bpe):
    nom = bpe["NOMRS"].str.strip()
    compl = bpe["CNOMRS"].str.strip() if "CNOMRS" in bpe else ""
    nom = np.where((compl != "") & (compl != nom), nom + " (" + compl + ")", nom)
    adresse = (bpe.get("NUMVOIE", "") + " " + bpe.get("TYPVOIE", "") + " "
               + bpe.get("LIBVOIE", "")).str.replace(r"\s+", " ", regex=True).str.strip()
    return pd.Series(nom, index=bpe.index), adresse


def noms_communes(essais=5):
    """4. Noms des communes (une requête par département, avec reprises).

    Les noms obtenus sont gardés dans data/noms_communes.json : si l'API ne
    répond pas, on reprend ceux du dernier appel réussi.
    """
    cache_f = DATA / "noms_communes.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    noms = {}
    for dep in DEPARTEMENTS:
        for essai in range(1, essais + 1):
            try:
                r = requests.get(f"https://geo.api.gouv.fr/departements/{dep}/communes",
                                 params={"fields": "nom,code"}, timeout=20)
                r.raise_for_status()
                noms.update({c["code"]: c["nom"] for c in r.json()})
                break
            except requests.RequestException as e:
                if essai < essais:
                    time.sleep(3 * essai)
                    continue
                du_cache = {c: n for c, n in cache.items() if c.startswith(dep)}
                print(f"  geo.api.gouv.fr injoignable pour le {dep} ({type(e).__name__}) : "
                      + (f"{len(du_cache)} noms repris de {cache_f.name}" if du_cache
                         else "codes Insee affichés"))
                noms.update(du_cache)
    if noms:
        cache_f.write_text(json.dumps({**cache, **noms}, ensure_ascii=False, indent=0,
                                      sort_keys=True))
    print(f"  noms de communes : {len(noms)}")
    return noms


def deleguee_la_plus_proche(arbre, adr, x, y):
    _, i = arbre.query(np.column_stack([x, y]))
    return adr["commune_deleguee"].to_numpy()[i]


def appliquer_couche_locale(eq, adr, arbre_adr, noms):
    """6. Couche locale : ajouter / supprimer / deplacer."""
    if not FICHIER_EQUIP_LOCAUX.exists():
        print(f"\nCouche locale : {FICHIER_EQUIP_LOCAUX.name} absent, rien à appliquer")
        return eq
    loc = pd.read_csv(FICHIER_EQUIP_LOCAUX, dtype=str, keep_default_na=False,
                      comment="#")
    manquantes = set(COLONNES_LOCALES) - set(loc.columns)
    if manquantes:
        raise SystemExit(f"{FICHIER_EQUIP_LOCAUX.name} : colonnes manquantes {manquantes}")
    print(f"\nCouche locale : {len(loc)} ligne(s)")
    if loc.empty:
        return eq

    nouveaux = []
    for n, l in loc.iterrows():
        ligne = f"  ligne {n + 2} ({l['action']} {l['type']} {l['nom']})"
        action = l["action"].strip().lower()
        if l["type"] not in TOUS_TYPES:
            if action in ("supprimer", "deplacer"):
                # Correction d'un équipement d'un type non retenu (ex. B210) :
                # gardée pour la traçabilité, sans effet sur le calcul.
                print(f"{ligne} : type hors calcul, correction notée sans effet")
            else:
                print(f"{ligne} : type inconnu de config.py, ignorée")
            continue
        try:
            lon, lat = float(l["lon"]), float(l["lat"])
        except ValueError:
            print(f"{ligne} : coordonnées illisibles, ignorée")
            continue
        x, y = VERS_L93.transform(lon, lat)

        if action == "ajouter":
            code = l["commune_insee"].strip()
            nouveaux.append({
                "id": f"LOCAL_{n + 2}", "type": l["type"], "libelle_type": TOUS_TYPES[l["type"]],
                "nom": l["nom"], "adresse": "", "depcom": code,
                "commune": noms.get(code, code), "commune_deleguee": "",
                "lon": lon, "lat": lat, "x": x, "y": y,
                "qualite_xy": "", "qualite_geoloc": "", "precision": "",
                "mal_geoloc": False, "origine": "local",
                "commentaire": l["commentaire"]})
            print(f"{ligne} : ajouté")
            continue

        if action not in ("supprimer", "deplacer"):
            print(f"{ligne} : action inconnue « {l['action']} », ignorée")
            continue
        cand = eq[(eq["type"] == l["type"]) & (eq["origine"] == "BPE")]
        if cand.empty:
            print(f"{ligne} : aucun équipement BPE de ce type, ignorée")
            continue
        d = np.hypot(cand["x"] - x, cand["y"] - y)
        if d.min() > DIST_LOCALE_KM * 1000:
            print(f"{ligne} : aucun équipement de ce type à moins de {DIST_LOCALE_KM} km "
                  f"(le plus proche à {d.min() / 1000:.1f} km), ignorée")
            continue
        cible = d.idxmin()
        vise = f"{eq.at[cible, 'nom']} à {eq.at[cible, 'commune']}, {d.min():.0f} m"
        if action == "supprimer":
            eq = eq.drop(index=cible)
            print(f"{ligne} : supprimé -> {vise}")
        else:
            eq.loc[cible, ["lon", "lat", "x", "y"]] = [lon, lat, x, y]
            eq.loc[cible, ["mal_geoloc", "origine", "commentaire"]] = [False, "BPE déplacé",
                                                                        l["commentaire"]]
            print(f"{ligne} : déplacé -> {vise}")

    if nouveaux:
        eq = pd.concat([eq, pd.DataFrame(nouveaux)], ignore_index=True)
    # Les positions ont pu changer : on recalcule la commune déléguée.
    dans = eq["depcom"] == CODE_COMMUNE
    eq["commune_deleguee"] = ""
    eq.loc[dans, "commune_deleguee"] = deleguee_la_plus_proche(
        arbre_adr, adr, eq.loc[dans, "x"], eq.loc[dans, "y"])
    return eq


def main():
    adr = pd.read_csv(FICHIER_ADRESSES)
    arbre_adr = cKDTree(adr[["x", "y"]].to_numpy())

    bpe = lire_bpe()
    compte = bpe["TYPEQU"].value_counts()
    bpe = coordonnees(bpe)

    # 3. Rayon autour de la commune
    dist, _ = arbre_adr.query(bpe[["x", "y"]].to_numpy())
    bpe["dist_commune_km"] = np.round(dist / 1000, 2)
    bpe = bpe[bpe["dist_commune_km"] <= RAYON_KM].copy()
    print(f"  à moins de {RAYON_KM} km de la commune : {len(bpe)}")

    print(f"\n{'Code':<6}{'Type':<22}{'14+61':>7}{'rayon':>7}{'commune':>9}")
    rayon = bpe["TYPEQU"].value_counts()
    dans_commune = bpe.loc[bpe["DEPCOM"] == CODE_COMMUNE, "TYPEQU"].value_counts()
    for code, lib in TYPES.items():
        alerte = "   <-- AUCUN : code à vérifier" if compte.get(code, 0) == 0 else ""
        print(f"{code:<6}{lib:<22}{compte.get(code, 0):>7}{rayon.get(code, 0):>7}"
              f"{dans_commune.get(code, 0):>9}{alerte}")

    noms = noms_communes()
    nom, adresse = nom_equipement(bpe)
    eq = pd.DataFrame({
        "id": "BPE_" + bpe.index.astype(str),
        "type": bpe["TYPEQU"], "libelle_type": bpe["TYPEQU"].map(TYPES),
        "nom": nom, "adresse": adresse, "depcom": bpe["DEPCOM"],
        "commune": bpe["DEPCOM"].map(lambda c: noms.get(c, c)),
        "commune_deleguee": "",
        "lon": bpe["lon"].round(6), "lat": bpe["lat"].round(6),
        "x": bpe["x"].round(1), "y": bpe["y"].round(1),
        "qualite_xy": bpe["QUALITE_XY"], "qualite_geoloc": bpe.get("QUALITE_GEOLOC", ""),
        "precision": bpe.get("TR_DIST_PRECISION", ""),
        "mal_geoloc": bpe["mal_geoloc"], "origine": "BPE", "commentaire": "",
    }).reset_index(drop=True)

    # 5. Commune déléguée des équipements de la commune
    dans = eq["depcom"] == CODE_COMMUNE
    eq.loc[dans, "commune_deleguee"] = deleguee_la_plus_proche(
        arbre_adr, adr, eq.loc[dans, "x"], eq.loc[dans, "y"])

    eq = appliquer_couche_locale(eq, adr, arbre_adr, noms)

    d, _ = arbre_adr.query(eq[["x", "y"]].to_numpy())
    eq["dist_commune_km"] = np.round(d / 1000, 2)
    eq = eq.sort_values(["type", "dist_commune_km"]).reset_index(drop=True)
    eq.to_csv(FICHIER_EQUIPEMENTS, index=False)
    print(f"\nÉcrit : {FICHIER_EQUIPEMENTS} ({len(eq)} équipements)")

    # Relecture : équipements de la commune par commune déléguée
    com = eq[eq["depcom"] == CODE_COMMUNE].sort_values(["commune_deleguee", "type"])
    print(f"\nÉquipements de {NOM_COMMUNE}, par commune déléguée ({len(com)}) :")
    for deleg, g in com.groupby("commune_deleguee"):
        print(f"\n  {deleg}")
        for _, r in g.iterrows():
            drapeau = "  [MAL GÉOLOCALISÉ]" if r["mal_geoloc"] else ""
            orig = "" if r["origine"] == "BPE" else f"  [{r['origine']}]"
            print(f"    {r['type']} {r['libelle_type']:<20} {str(r['nom'])[:42]:<42} "
                  f"{str(r['adresse'])[:30]}{drapeau}{orig}")

    mal = com[com["mal_geoloc"]]
    print(f"\nÀ corriger : {len(mal)} équipement(s) de la commune mal géolocalisé(s)")
    for _, r in mal.iterrows():
        print(f"  {r['type']} {r['libelle_type']:<20} {r['nom']} | {r['adresse']} | "
              f"qualité {r['qualite_xy']}, géoloc {r['qualite_geoloc']}, "
              f"erreur {r['precision']} | {r['lon']}, {r['lat']}")
    print(f"  (dans le rayon, toutes communes : {int(eq['mal_geoloc'].sum())})")


if __name__ == "__main__":
    main()
