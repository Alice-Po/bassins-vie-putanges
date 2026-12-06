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
def communes_geo(essais=5, rafraichir=True):
    """Nom, centre et population des communes (geo.api.gouv.fr), avec cache."""
    cache_f = DATA / "communes_geo.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    for dep in (DEPARTEMENTS_CANDIDATS if rafraichir or not cache else []):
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
        prop = cand[["nom", "depcom", "nom"]].set_axis(["pole", "depcom", "commune"], axis=1)
        prop = prop.assign(lon="", lat="", note=cand["critere"].to_numpy())
        prop.to_csv(FICHIER_POLES_CONFIG, index=False)
        print(f"\nProposition écrite dans {FICHIER_POLES_CONFIG} (à valider ; lon/lat "
              "facultatifs pour viser un autre point que le centre de la commune).")


# --- 2. Modèle ----------------------------------------------------------------------
from config import CHEF_LIEU, FICHIER_SYNTHESE, NOM_COMMUNE, RACINE, RESULTATS  # noqa: E402
from config_emprise import (ALPHA, BETA, BETAS_CALIBRATION, BETAS_SENSIBILITE,  # noqa: E402
                            FAMILLE_DEFAUT, FAMILLES_DETAIL, FAMILLES_EMPRISE,
                            FICHIER_CALIBRATION,
                            FICHIER_DUREES_POLES, FICHIER_EMPRISE_ADR, FICHIER_EMPRISE_CD,
                            FICHIER_ENQUETE, FICHIER_POLES, FICHIER_RATTRAPAGE,
                            FICHIER_SENSIBILITE, TEMPS_MIN_MIN)

BOURG = CHEF_LIEU[1]
POPULATION = ("population", "Toutes familles")
# Contrôle de convergence vers le pôle le plus proche (beta grand).
BETAS_CONTROLE = [5.0, 10.0]


def charger_poles():
    cfg = pd.read_csv(FICHIER_POLES_CONFIG, dtype=str).fillna("")
    if BOURG in set(cfg["pole"]) and cfg.iloc[0]["pole"] != BOURG:
        raise SystemExit(f"data/poles.csv : le bourg ({BOURG}) doit être en première ligne.")
    geo = communes_geo(rafraichir=False).set_index("depcom")
    bpe = bpe_par_commune().set_index("depcom")
    manquants = sorted(set(cfg["depcom"]) - set(geo.index))
    if manquants:
        raise SystemExit(f"Communes inconnues de geo.api.gouv.fr : {manquants}")
    lignes = []
    for pole, g in cfg.groupby("pole", sort=False):
        avec = g[g["lon"] != ""]
        if len(avec):
            lon, lat, point = float(avec.iloc[0]["lon"]), float(avec.iloc[0]["lat"]), "manuel"
        else:
            c = geo.loc[g.iloc[0]["depcom"]]
            lon, lat, point = c["lon"], c["lat"], "centre de la commune (geo.api.gouv.fr)"
        eq = bpe.reindex(g["depcom"]).fillna(0)
        lignes.append({
            "pole": pole, "communes": ", ".join(geo.loc[g["depcom"], "nom"]),
            "lon": lon, "lat": lat, "point_vise": point,
            "population": int(geo.loc[g["depcom"], "population"].fillna(0).sum()),
            **{f"equip_{d}": int(eq.get(f"equip_{d}", pd.Series(0)).sum())
               for doms in FAMILLES_EMPRISE.values() for d in doms},
        })
    poles = pd.DataFrame(lignes)
    poles["equipements"] = poles[[f"equip_{d}" for doms in FAMILLES_EMPRISE.values()
                                  for d in doms]].sum(axis=1)
    return poles


def matrice_poles(adr, poles, lot=100):
    """Temps de trajet adresses x pôles (minutes), service table d'OSRM par lots."""
    P = poles[["lon", "lat"]].to_numpy()
    T = np.full((len(adr), len(P)), np.nan)
    recalage = None
    for d in range(0, len(adr), lot):
        rep = osrm.table(adr[["lon", "lat"]].to_numpy()[d:d + lot], P)
        T[d:d + lot] = osrm.en_tableau(rep["durations"]) / 60
        recalage = [w["distance"] for w in rep["destinations"]]
    np.save(FICHIER_DUREES_POLES, T)
    for nom, r in zip(poles["pole"], recalage):
        if r > 300:
            print(f"  ATTENTION {nom} : point visé à {r:.0f} m de la route la plus proche")
    if np.isnan(T).any():
        print(f"  ATTENTION {np.isnan(T).sum()} couple(s) adresse x pôle non routable(s)")
    return T


def huff(T, A, alpha=ALPHA, beta=BETA):
    """Probabilités (adresses x pôles) ; chaque ligne somme à 1."""
    w = np.where(np.isnan(T), 0.0,
                 np.power(A, alpha) / np.power(np.maximum(T, TEMPS_MIN_MIN), beta))
    return w / w.sum(axis=1, keepdims=True)


def variantes(poles):
    """(mesure, famille) -> attractivité de chaque pôle."""
    v = {("équipements", f): poles[[f"equip_{d}" for d in doms]].sum(axis=1).to_numpy(float)
         for f, doms in FAMILLES_EMPRISE.items()}
    v[POPULATION] = poles["population"].to_numpy(float)
    return v


def ordre_cd():
    """Même ordre que le graphique du site : de la plus tournée vers Putanges-le-Lac
    à la plus tournée vers l'extérieur (part moyenne hors commune)."""
    syn = pd.read_csv(FICHIER_SYNTHESE)
    return list(syn.groupby("commune_deleguee")["part_hors_commune"].mean()
                .sort_values().index)


def facteur_rattrapage(t, A, b, alpha, beta):
    """Coefficient à appliquer à l'attractivité du bourg (indice b) pour égaler le
    meilleur autre pôle, pour une adresse de temps t : résolution directe de
    F^alpha * A_b^alpha / t_b^beta = max_k A_k^alpha / t_k^beta."""
    w = np.power(A, alpha) / np.power(np.maximum(t, TEMPS_MIN_MIN), beta)
    w = np.where(np.isnan(w), 0, w)
    autres = np.delete(np.arange(len(A)), b)
    k = autres[np.argmax(w[autres])]
    return (w[k] / w[b]) ** (1 / alpha), k


def calibrer(enquete, T, A, cd_adr, noms, alpha=ALPHA, grille=BETAS_CALIBRATION):
    """Recherche de beta sur une grille : minimise la somme des carrés des écarts entre
    probabilité moyenne modélisée et part déclarée, par commune déléguée et par pôle.
    enquete : DataFrame commune_deleguee, pole, part_declaree (parts entre 0 et 1)."""
    inconnus = set(enquete["pole"]) - set(noms)
    if inconnus:
        print(f"  calibration : pôles inconnus ignorés : {sorted(inconnus)}")
    e = enquete[enquete["pole"].isin(noms)]
    res = []
    for beta in grille:
        m = (pd.DataFrame(huff(T, A, alpha, beta), columns=noms)
             .assign(commune_deleguee=cd_adr).groupby("commune_deleguee").mean())
        mod = [m.at[r.commune_deleguee, r.pole] for r in e.itertuples()]
        res.append({"beta": beta, "ecart_quadratique": float(
            np.sum((np.array(mod) - e["part_declaree"].to_numpy()) ** 2)),
            "couples": len(e)})
    res = pd.DataFrame(res)
    return res, float(res.loc[res["ecart_quadratique"].idxmin(), "beta"])


def fr(x, d=0):
    return f"{x:.{d}f}".replace(".", ",")


def a_pole(nom):
    return "au bourg de Putanges" if nom == BOURG else f"à {nom}"


def couleurs(poles, dominants):
    """Couleur stable par pôle : reprise de la palette de la carte existante quand
    le pôle y figure, sinon teintes restantes par ordre d'importance, sinon gris."""
    teintes = ["#257de0", "#f47230", "#00b894", "#f2a600",
               "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
    ancienne = dict(pd.read_csv(RESULTATS / "palette.csv")[["destination", "couleur"]].values)
    pal = {BOURG: teintes[0]} if BOURG in set(poles["pole"]) else {}
    ordre = [p for p in dominants.index if p != BOURG]
    for p in ordre:
        if ancienne.get(p) in teintes:
            pal[p] = ancienne[p]
    libres = [t for t in teintes if t not in pal.values()]
    for p in ordre:
        if p not in pal and libres:
            pal[p] = libres.pop(0)
    return {p: pal.get(p, "#9e9e9e") for p in poles["pole"]}


def calcul():
    adr = pd.read_csv(FICHIER_ADRESSES)
    poles = charger_poles()
    noms = list(poles["pole"])
    # Le bourg peut être absent de la liste : pas d'indice d'emprise ni de facteur
    # de rattrapage dans ce cas (le modèle partage alors entre les seuls pôles listés).
    b = noms.index(BOURG) if BOURG in noms else None
    print(f"{len(poles)} pôles : {', '.join(noms)}")
    T = matrice_poles(adr, poles)
    cd = adr["commune_deleguee"].to_numpy()
    cds = ordre_cd()
    var = variantes(poles)
    proche = np.nanargmin(T, axis=1)

    # Temps médian vers chaque pôle, par commune déléguée.
    tmed = (pd.DataFrame(T, columns=noms).assign(commune_deleguee=cd)
            .groupby("commune_deleguee").median().reindex(cds))

    # --- Par adresse et par commune déléguée (beta par défaut) ---------------------
    par_adr, par_cd = [], []
    for (mesure, famille), A in var.items():
        P = huff(T, A)
        assert np.allclose(P.sum(axis=1), 1), "les probabilités ne somment pas à 1"
        o = np.argsort(-P, axis=1)
        d = pd.DataFrame(np.round(P, 4), columns=[f"P_{n}" for n in noms])
        d.insert(0, "famille", famille)
        d.insert(0, "mesure", mesure)
        d.insert(0, "commune_deleguee", cd)
        d.insert(0, "id_adresse", adr["id"])
        d["pole_dominant"] = np.array(noms)[o[:, 0]]
        d["deuxieme_pole"] = np.array(noms)[o[:, 1]]
        d["marge"] = np.round(P[np.arange(len(P)), o[:, 0]] - P[np.arange(len(P)), o[:, 1]], 4)
        if b is not None:
            d["indice_emprise"] = np.round(1 - P[:, b], 4)
        d["pole_le_plus_proche"] = np.array(noms)[proche]
        par_adr.append(d)
        moy = pd.DataFrame(P, columns=noms).assign(c=cd).groupby("c").mean()
        dom = pd.crosstab(cd, d["pole_dominant"], normalize="index")
        for c in cds:
            for j, n in enumerate(noms):
                par_cd.append({"commune_deleguee": c, "adresses": int((cd == c).sum()),
                               "mesure": mesure, "famille": famille, "beta": BETA,
                               "pole": n, "probabilite_moyenne": round(moy.at[c, n], 4),
                               "part_adresses_pole_dominant": round(dom.at[c, n], 4)
                               if n in dom.columns else 0.0,
                               "minutes_mediane": round(tmed.at[c, n], 1)})
    emp_adr = pd.concat(par_adr, ignore_index=True)
    emp_adr.to_csv(FICHIER_EMPRISE_ADR, index=False)
    emp_cd = pd.DataFrame(par_cd)
    emp_cd.to_csv(FICHIER_EMPRISE_CD, index=False)

    # --- Facteur de rattrapage (adresse médiane de chaque commune déléguée) ---------
    ratt = []
    for c in (cds if b is not None else []):
        sous = adr[adr["commune_deleguee"] == c]
        m = adresse_mediane(sous)
        i = int(m.name)
        for (mesure, famille), A in var.items():
            for beta in sorted(set(BETAS_SENSIBILITE) | {BETA}):
                f, k = facteur_rattrapage(T[i], A, b, ALPHA, beta)
                ratt.append({"commune_deleguee": c, "mesure": mesure, "famille": famille,
                             "beta": beta,
                             "adresse_mediane": f"{m['numero']} {m['nom_voie']}".strip(),
                             "minutes_bourg": round(T[i, b], 1),
                             "pole_rival": noms[k], "minutes_rival": round(T[i, k], 1),
                             "facteur": round(f, 2), "bourg_deja_premier": bool(f <= 1)})
    ratt = pd.DataFrame(ratt)
    if b is not None:
        ratt.to_csv(FICHIER_RATTRAPAGE, index=False)
    else:
        FICHIER_RATTRAPAGE.unlink(missing_ok=True)
        print("  bourg absent des pôles : pas de facteur de rattrapage")

    # --- Sensibilité --------------------------------------------------------------
    sens = []
    for (mesure, famille), A in var.items():
        for beta in BETAS_SENSIBILITE + BETAS_CONTROLE:
            P = huff(T, A, ALPHA, beta)
            dom_adr = P.argmax(axis=1)
            moy = pd.DataFrame(P, columns=noms).assign(c=cd).groupby("c").mean()
            for c in cds:
                s = cd == c
                sens.append({"commune_deleguee": c, "mesure": mesure, "famille": famille,
                             "beta": beta, "pole_dominant": moy.loc[c].idxmax(),
                             "probabilite_pole_dominant": round(moy.loc[c].max(), 3),
                             **({"probabilite_bourg": round(moy.at[c, BOURG], 3),
                                 "indice_emprise": round(1 - moy.at[c, BOURG], 3)}
                                if b is not None else {}),
                             "part_adresses_dominant_egal_plus_proche":
                                 round(float((dom_adr[s] == proche[s]).mean()), 3)})
    sens = pd.DataFrame(sens)
    sens.to_csv(FICHIER_SENSIBILITE, index=False)

    # --- Calibration (si une enquête est disponible) -----------------------------
    if FICHIER_ENQUETE.exists():
        enq = pd.read_csv(FICHIER_ENQUETE)
        if len(enq):
            res, best = calibrer(enq, T, var[("équipements", FAMILLE_DEFAUT)], cd, noms)
            res.to_csv(FICHIER_CALIBRATION, index=False)
            print(f"Calibration sur l'enquête : beta = {fr(best, 1)}")

    # --- Tableau des pôles --------------------------------------------------------
    tab = poles.copy()
    for c in cds:
        tab[f"minutes_depuis_{c}"] = tmed.loc[c].round(1).to_numpy()
    tab.to_csv(FICHIER_POLES, index=False)

    dominants = (emp_adr.groupby("pole_dominant").size()
                 .reindex(noms, fill_value=0).sort_values(ascending=False))
    pal = couleurs(poles, dominants)
    return dict(adr=adr, poles=poles, noms=noms, T=T, cds=cds, var=var, emp_adr=emp_adr,
                emp_cd=emp_cd, ratt=ratt, sens=sens, pal=pal, tmed=tmed, b=b,
                dominants_ordre=list(dominants.index))


# --- 3. Restitution -----------------------------------------------------------------
import html  # noqa: E402

import folium  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PAGE = RACINE / "page"
GRIS = "#9e9e9e"
TEXTE, TEXTE_2 = "#191919", "#666666"
e = html.escape


def slug(f):
    return {"Commerces": "commerces", "Santé et action sociale": "sante", "Sports, loisirs, culture": "loisirs",
            "Services aux particuliers": "services"}[f]


def legende_poles(r):
    """Pôles colorés dans l'ordre d'importance, puis « autres pôles » en gris."""
    pal = r["pal"]
    ordre = ([BOURG] if BOURG in r["noms"] else []) + [
        p for p in r["dominants_ordre"] if p != BOURG and pal[p] != GRIS]
    return ordre, [p for p in r["noms"] if pal[p] == GRIS]


def graphiques(r):
    pal, cds = r["pal"], r["cds"]
    ordre, gris = legende_poles(r)
    nadr = r["adr"].groupby("commune_deleguee").size()
    fichiers = {}
    for famille in FAMILLES_EMPRISE:
        g = r["emp_cd"][(r["emp_cd"]["mesure"] == "équipements")
                        & (r["emp_cd"]["famille"] == famille)]
        t = g.pivot(index="commune_deleguee", columns="pole", values="probabilite_moyenne")
        t = t.reindex(cds[::-1])          # le bourg en haut, comme sur le site
        series = {p: t[p].to_numpy() * 100 for p in ordre}
        if gris:
            series["Autres pôles"] = t[gris].sum(axis=1).to_numpy() * 100
        fig, ax = plt.subplots(figsize=(10, 6.4), dpi=200)
        y = np.arange(len(t))
        gauche = np.zeros(len(t))
        for nom, v in series.items():
            coul = GRIS if nom == "Autres pôles" else pal[nom]
            lib = "Bourg de Putanges" if nom == BOURG else nom
            ax.barh(y, v, left=gauche, height=0.62, color=coul, label=lib,
                    edgecolor="#ffffff", linewidth=1.5)
            for i, (x0, w) in enumerate(zip(gauche, v)):
                if w >= 8:
                    lum = sum(c * k for c, k in zip(matplotlib.colors.to_rgb(coul),
                                                    (.2126, .7152, .0722)))
                    ax.text(x0 + w / 2, i, f"{w:.0f} %", ha="center", va="center",
                            fontsize=8, color="#ffffff" if lum < .45 else TEXTE)
            gauche += v
        for i, c in enumerate(t.index):
            if r["b"] is not None:
                txt = f"{(1 - t.at[c, BOURG]) * 100:.0f} % hors de\n{NOM_COMMUNE}"
            else:
                pd_ = g[(g["commune_deleguee"] == c)].set_index("pole")
                prem = pd_["part_adresses_pole_dominant"].idxmax()
                txt = (f"{prem} premier pôle\nde {pd_.at[prem, 'part_adresses_pole_dominant'] * 100:.0f} %"
                       " des adresses")
            ax.text(101.5, i, txt, va="center", ha="left", fontsize=9, color=TEXTE)
        ax.set_yticks(y, [f"{c}\n{nadr[c]} adresses" for c in t.index], fontsize=9,
                      color=TEXTE)
        ax.set_xlim(0, 100)
        ax.set_xticks([0, 25, 50, 75, 100], ["0 %", "25 %", "50 %", "75 %", "100 %"],
                      fontsize=8, color=TEXTE_2)
        ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.xaxis.grid(True, color="#e6e6e6", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_title(f"{famille} : part de chaque pôle selon le modèle\n"
                     f"Moyenne des adresses ; taille d'un pôle = nombre d'équipements",
                     loc="left", fontsize=11.5, color=TEXTE, fontweight="bold")
        ax.legend(loc="upper left", bbox_to_anchor=(0, -0.06), ncol=4, frameon=False,
                  fontsize=8.5, handlelength=1.2, labelcolor=TEXTE, columnspacing=1.6)
        fig.text(0.01, 0.005, "Sources : Insee, BPE 2025 ; BAN ; temps de trajet OSRM sur "
                 "le réseau routier OpenStreetMap au 5 décembre 2026 (date de l'extrait).",
                 fontsize=7, color=TEXTE_2)
        fig.subplots_adjust(left=0.22, right=0.84, top=0.87, bottom=0.22)
        f = PAGE / f"emprise_{slug(famille)}.png"
        fig.savefig(f, facecolor="#ffffff")
        plt.close(fig)
        fichiers[famille] = f
    return fichiers


def carte(r):
    adr, pal, noms, poles = r["adr"], r["pal"], r["noms"], r["poles"]
    m = folium.Map(location=[adr["lat"].mean(), adr["lon"].mean()], zoom_start=11,
                   tiles="OpenStreetMap", control_scale=True)
    lib = {n: ("bourg de Putanges" if n == BOURG else n) for n in noms}
    for k, famille in enumerate(FAMILLES_EMPRISE):
        d = r["emp_adr"][(r["emp_adr"]["mesure"] == "équipements")
                         & (r["emp_adr"]["famille"] == famille)]
        P = d[[f"P_{n}" for n in noms]].to_numpy()
        o = np.argsort(-P, axis=1)[:, :3]
        feats = []
        for i, row in enumerate(d.itertuples(index=False)):
            top = " · ".join(f"{lib[noms[j]]} {P[i, j] * 100:.0f} %" for j in o[i])
            a = adr.iloc[i]
            feats.append({"type": "Feature",
                          "geometry": {"type": "Point", "coordinates": [a["lon"], a["lat"]]},
                          "properties": {"c": pal[row.pole_dominant],
                                         "info": f"{row.commune_deleguee} — {top}"}})
        couche = folium.FeatureGroup(name=famille, overlay=True, show=(k == 0))
        folium.GeoJson(
            {"type": "FeatureCollection", "features": feats},
            marker=folium.CircleMarker(radius=3, weight=0.5, fill=True, fill_opacity=0.9),
            style_function=lambda f: {"fillColor": f["properties"]["c"], "color": "#ffffff",
                                      "weight": 0.5, "fillOpacity": 0.9},
            tooltip=folium.GeoJsonTooltip(fields=["info"], labels=False),
        ).add_to(couche)
        couche.add_to(m)
    gp = folium.FeatureGroup(name="Pôles", show=True)
    for p in poles.itertuples():
        folium.CircleMarker([p.lat, p.lon], radius=8, color="#000000", weight=2, fill=True,
                            fill_color=pal[p.pole], fill_opacity=1,
                            tooltip=(f"<b>{e(lib[p.pole])}</b><br>{p.equipements} équipements, "
                                     f"{p.population:,} habitants".replace(",", " "))).add_to(gp)
        folium.Marker([p.lat, p.lon], icon=folium.DivIcon(
            class_name="lbl", icon_size=(180, 20), icon_anchor=(-10, 10), html=(
                f'<div style="font:600 12px sans-serif;color:{TEXTE};text-shadow:0 0 3px #fff,'
                f'0 0 3px #fff,0 0 3px #fff">{e(lib[p.pole])}</div>'))).add_to(gp)
    gp.add_to(m)
    noms_cd = folium.FeatureGroup(name="Noms des communes déléguées", show=True)
    for c, g in adr.groupby("commune_deleguee"):
        folium.Marker([g["lat"].median(), g["lon"].median()], icon=folium.DivIcon(
            class_name="lbl", icon_size=(160, 20), icon_anchor=(80, 10), html=(
                f'<div style="font:600 11px sans-serif;color:{TEXTE_2};text-align:center;'
                f'text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff">{e(c)}</div>'))
                      ).add_to(noms_cd)
    noms_cd.add_to(m)
    # Cadrage sur les adresses ; dézoomer d'un cran pour voir les pôles.
    m.fit_bounds([[adr["lat"].min(), adr["lon"].min()], [adr["lat"].max(), adr["lon"].max()]],
                 padding_top_left=(250, 20), padding_bottom_right=(230, 20))
    folium.LayerControl(collapsed=False, position="topright").add_to(m)
    ordre, gris = legende_poles(r)
    pastille = ('<span style="display:inline-block;width:12px;height:12px;border-radius:6px;'
                'background:{};margin-right:6px;vertical-align:-1px"></span>')
    items = "".join(f"<div>{pastille.format(pal[p])}{e(lib[p])}</div>" for p in ordre)
    if gris:
        items += (f'<div title="{e(", ".join(gris))}">{pastille.format(GRIS)}Autres pôles '
                  f'<span style="color:{TEXTE_2}">({len(gris)})</span></div>')
    m.get_root().html.add_child(folium.Element(f"""
    <style>.lbl,.lbl *{{pointer-events:none !important}}</style>
    <div style="position:fixed;bottom:48px;left:12px;z-index:9999;background:#fff;
         padding:10px 12px;border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.25);
         font:12px/1.6 sans-serif;color:{TEXTE}">
      <div style="font-weight:600;margin-bottom:4px">Premier pôle de l'adresse<br>
      selon le modèle</div>{items}
      <div style="color:{TEXTE_2};margin-top:6px;max-width:220px">Petits points : adresses.
      Gros points cerclés : pôles. Survoler une adresse pour ses trois premiers pôles.</div>
    </div>"""))
    f = RESULTATS / "carte_emprise.html"
    m.save(f)
    (PAGE / "carte_emprise.html").write_bytes(f.read_bytes())
    return f


def phrases(r):
    if r["b"] is None:
        return phrases_sans_bourg(r)
    out = []
    g = r["emp_cd"][(r["emp_cd"]["mesure"] == "équipements")
                    & (r["emp_cd"]["famille"] == FAMILLE_DEFAUT)]
    rt = r["ratt"][(r["ratt"]["mesure"] == "équipements")
                   & (r["ratt"]["famille"] == FAMILLE_DEFAUT) & (r["ratt"]["beta"] == BETA)]
    for c in r["cds"]:
        s = g[g["commune_deleguee"] == c].set_index("pole")["probabilite_moyenne"]
        s = s.sort_values(ascending=False)
        n = int(g[g["commune_deleguee"] == c]["adresses"].iloc[0])
        autres = [p for p in s.index if p != BOURG][:2]
        liste = [f"{s[p] * 100:.0f} % {a_pole(p)}" for p in autres]
        bourg = f"{s[BOURG] * 100:.0f} % au bourg de Putanges"
        if s.index[0] == BOURG:
            parts = [bourg] + liste
        else:
            parts = liste + [bourg]
        enum = ", ".join(parts[:-1]) + " et " + parts[-1]
        qui = (f"les {n} adresses du bourg de Putanges" if c == BOURG
               else f"les habitants {de(c)} ({n} adresses)")
        f = rt[rt["commune_deleguee"] == c].iloc[0]
        if f["bourg_deja_premier"]:
            fin = "le bourg est déjà le premier pôle de l'adresse médiane de la commune déléguée"
        else:
            fin = (f"pour que le bourg devienne le premier pôle de son adresse médiane, il "
                   f"devrait être {fr(f['facteur'], 1)} fois plus équipé (le premier pôle est "
                   f"aujourd'hui {f['pole_rival'] if f['pole_rival'] != BOURG else 'le bourg'})")
        out.append(f"Pour {qui}, le modèle donne {enum} pour les commerces ; {fin}.")
    return out


def phrases_sans_bourg(r):
    out = []
    g = r["emp_cd"][(r["emp_cd"]["mesure"] == "équipements")
                    & (r["emp_cd"]["famille"] == FAMILLE_DEFAUT)]
    for c in r["cds"]:
        s = g[g["commune_deleguee"] == c].set_index("pole")
        p = s["probabilite_moyenne"].sort_values(ascending=False)
        n = int(s["adresses"].iloc[0])
        enum = ", ".join(f"{k} ({v * 100:.0f} %)" for k, v in list(p.items())[:-1])
        enum += f" et {p.index[-1]} ({p.iloc[-1] * 100:.0f} %)"
        prem = s["part_adresses_pole_dominant"].idxmax()
        part = s.at[prem, "part_adresses_pole_dominant"] * 100
        qui = (f"les {n} adresses du bourg de Putanges" if c == BOURG
               else f"les habitants {de(c)} ({n} adresses)")
        out.append(f"Pour {qui}, le modèle partage les commerces entre {enum} ; "
                   f"{prem} est le premier pôle de {part:.0f} % des adresses.")
    return out


def de(nom):
    if nom.startswith("Les "):
        return "des " + nom[4:]
    if nom.startswith("Le "):
        return "du " + nom[3:]
    return ("d'" if nom[0] in "AEIOUÉÈÂ" else "de ") + nom


def encre(h):
    r_, g_, b_ = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return "#fff" if .2126 * r_ + .7152 * g_ + .0722 * b_ < .45 else "#191919"


def section(r, phr):
    pal, cds = r["pal"], r["cds"]
    poles = r["poles"].copy()
    # Tableau des pôles : du plus proche au plus lointain (temps médian sur la commune).
    poles["med"] = np.nanmedian(r["T"], axis=0)
    poles = poles.sort_values("med")
    fam_cols = [(f, [f"equip_{d}" for d in doms]) for f, doms in FAMILLES_EMPRISE.items()]
    tete = ("<th>Pôle</th><th class=n>Habitants</th>"
            + "".join(f"<th class=n>{e(f)}<small>équipements</small></th>" for f, _ in fam_cols)
            + "".join(f"<th class=n>{e(c)}<small>min</small></th>" for c in cds))
    lignes = ""
    for p in poles.itertuples():
        nom = "Bourg de Putanges" if p.pole == BOURG else p.pole
        info = p.communes if p.communes != p.pole else ""
        lignes += (f'<tr><th><i style="background:{pal[p.pole]}"></i>{e(nom)}'
                   + (f"<small>{e(info)}</small>" if info and p.pole != BOURG else "")
                   + f"</th><td class=n>{p.population:,}</td>".replace(",", " ")
                   + "".join(f"<td class=n>{sum(getattr(p, c) for c in cols)}</td>"
                             for _, cols in fam_cols)
                   + "".join(f"<td class=n>{r['tmed'].at[c, p.pole]:.0f}</td>" for c in cds)
                   + "</tr>")
    boutons = "".join(
        f'<button type="button" data-f="{slug(f)}"{" aria-pressed=true" if f == FAMILLE_DEFAUT else ""}>'
        f"{e(f)}</button>" for f in FAMILLES_EMPRISE)
    li = "".join(f"<li>{e(p)}</li>" for p in phr)
    # Sensibilité : premier pôle de chaque commune déléguée selon les variantes.
    s = r["sens"][r["sens"]["beta"].isin(BETAS_SENSIBILITE)]
    stab = s.groupby("commune_deleguee")["pole_dominant"].nunique()
    stables = [c for c in cds if stab[c] == 1]
    nvar = len(s.groupby(["mesure", "famille"]))

    nb = len(s.groupby(["mesure", "famille", "beta"]))

    def liste(xs, mot):
        xs = list(xs)
        return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + f" {mot} " + xs[-1]
    hesite = []
    for c in cds:
        if stab[c] > 1:
            v = s[s["commune_deleguee"] == c]["pole_dominant"].value_counts()
            hesite.append(f"{c} ({liste(v.index, 'ou')}, {v.iloc[0]} variantes sur {nb} "
                          f"pour {v.index[0]})")
    sens_txt = (f"Le résultat a été recalculé avec {nvar} mesures de la taille (les quatre "
                f"familles et la population) et un exposant du temps de "
                f"{fr(BETAS_SENSIBILITE[0], 1)} à {fr(BETAS_SENSIBILITE[-1], 0)}, soit {nb} "
                f"variantes. "
                + (f"Le premier pôle ne change jamais pour {liste(stables, 'et')}. "
                   if stables else "")
                + (f"Il change pour {' ; '.join(hesite)}." if hesite else ""))
    if r["b"] is None:
        villes = ", ".join(r["noms"][:-1]) + " et " + r["noms"][-1]
        intro = (f"Le calcul précédent retient l'équipement le plus proche. Cette section "
                 f"regarde autre chose : entre les villes moyennes autour, {villes}, laquelle "
                 f"attire le plus chaque adresse ? On accepte souvent de faire plus de route "
                 f"vers une ville plus grande, où l'on trouve tout en un seul déplacement. Un "
                 f"modèle, c'est-à-dire une formule simple appliquée à chaque adresse, partage "
                 f"les déplacements entre ces villes selon leur taille et le temps de trajet. "
                 f"Le bourg de Putanges et Caen ne sont pas dans le calcul : les parts se "
                 f"lisent entre ces {len(r['noms'])} villes seulement, et ne disent pas quelle "
                 f"part des achats se fait au bourg ou ailleurs. Écoles et collège sont "
                 f"laissés de côté : c'est la carte scolaire qui décide.")
        note_phr = ("Le « premier pôle » d'une adresse est la ville à laquelle le modèle donne "
                    "la plus grande part.")
        note_poles = (f"Les {len(r['noms'])} villes moyennes autour de Putanges-le-Lac. Équipements "
                      "de la Base permanente des équipements 2025 ; à droite, temps de trajet "
                      "médian en voiture depuis chaque commune déléguée.")
        ligne5 = ("Le premier pôle d'une adresse est la ville à laquelle le modèle donne la "
                  "plus grande part ; c'est lui qui colore la carte.")
    else:
        intro = ("Le calcul précédent retient l'équipement le plus proche. Mais on accepte "
                 "souvent de faire plus de route vers une ville plus grande, où l'on trouve tout "
                 "en un seul déplacement. Cette section estime cet effet avec un modèle, "
                 "c'est-à-dire une formule simple appliquée à chaque adresse : elle partage les "
                 "déplacements des habitants entre les villes autour (les « pôles ») selon leur "
                 "taille et le temps de trajet. Écoles et collège sont laissés de côté : c'est "
                 "la carte scolaire qui décide.")
        note_phr = ("L'adresse médiane est l'adresse située au milieu de la commune déléguée. "
                    "Le « premier pôle » est celui auquel le modèle donne la plus grande part.")
        note_poles = ("Communes à moins de 45 minutes du milieu de Putanges-le-Lac ayant au "
                      "moins 18 sortes d'équipements de la gamme intermédiaire de l'Insee "
                      "(banque, supermarché, laboratoire, piscine…) ou au moins 2 000 habitants, "
                      "plus Briouze, Flers, Argentan et Falaise. Équipements de la Base "
                      "permanente des équipements 2025 ; à droite, temps de trajet médian en "
                      "voiture depuis chaque commune déléguée.")
        ligne5 = ("Le facteur de rattrapage est le nombre par lequel il faudrait multiplier "
                  "les équipements du bourg pour qu'il devienne le premier pôle de l'adresse "
                  "médiane.")
    return f"""
<style>
.emp h3{{font-family:"Red Hat Display",sans-serif;font-size:19px;margin:1.6em 0 .4em}}
.emp .choix{{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}}
.emp .choix button{{font:inherit;font-size:14px;padding:5px 12px;border:1px solid #c9c9c9;
  border-radius:16px;background:#fff;cursor:pointer}}
.emp .choix button[aria-pressed=true]{{background:#191919;color:#fff;border-color:#191919}}
.emp table.pol{{min-width:1200px}} .emp table.pol td{{background:#fafafa}}
.emp table.pol tbody th{{min-width:200px}}
.emp table.pol th i{{display:inline-block;width:10px;height:10px;border-radius:5px;margin-right:6px}}
.emp dl.fam-def{{max-width:80ch;margin:.6em 0;font-size:15px}}
.emp dl.fam-def dt{{font-weight:600;margin-top:.6em}} .emp dl.fam-def dd{{margin:0;color:var(--mute)}}
.emp ol{{max-width:80ch;padding-left:1.2em}} .emp ol li{{margin:.35em 0}}
</style>
<section class="emp">
<h2>L'effet de masse des villes autour de Putanges-le-Lac</h2>
<p class="sub">{e(intro)}</p>
<h3>Une phrase par commune déléguée</h3>
<p class="note">{e(note_phr)}</p>
<ul class="ph">{li}</ul>
<h3>Ce que compte chaque famille</h3>
<p class="note">La taille d'une ville est son nombre d'équipements dans la famille, d'après la Base permanente des équipements de l'Insee. Chaque équipement compte pour un : un supermarché pèse autant qu'une boulangerie, un hôpital autant qu'un cabinet d'infirmier.</p>
<dl class="fam-def">{"".join(f"<dt>{e(f)}</dt><dd>{e(FAMILLES_DETAIL[f])}</dd>" for f in FAMILLES_EMPRISE)}</dl>
<h3>Part de chaque pôle, par commune déléguée</h3>
<div class="choix" role="group" aria-label="Famille de besoins">{boutons}</div>
<img id="emp-img" src="emprise_{slug(FAMILLE_DEFAUT)}.png" alt="Part moyenne de chaque pôle selon le modèle, par commune déléguée">
<p class="note">{e(sens_txt)}</p>
<h3>La carte : le premier pôle de chaque adresse</h3>
<p class="note">Une couche par famille de besoins. <a href="carte_emprise.html">Ouvrir la carte en plein écran</a>.</p>
<iframe class="carte" src="carte_emprise.html" title="Carte du premier pôle de chaque adresse selon le modèle"></iframe>
<h3>Les pôles retenus</h3>
<p class="note">{e(note_poles)}</p>
<div class="scroll"><table class="pol"><thead><tr>{tete}</tr></thead><tbody>{lignes}</tbody></table></div>
<h3>La méthode en cinq lignes</h3>
<ol>
<li>Pour chaque adresse et chaque pôle, on calcule une attirance : la taille du pôle (son nombre d'équipements de la famille) divisée par le carré du temps de trajet en voiture.</li>
<li>Exemple : un pôle quatre fois plus gros mais à deux fois plus de route attire autant (4 ÷ 2² = 1). On accepte de faire deux fois plus de route pour un pôle quatre fois plus gros.</li>
<li>La part d'un pôle est son attirance divisée par la somme des attirances de tous les pôles : pour chaque adresse, les parts font 100 %.</li>
<li>Les parts des adresses sont ensuite moyennées par commune déléguée.</li>
<li>{e(ligne5)}</li>
</ol>
<p class="note">C'est le <a href="https://en.wikipedia.org/wiki/Huff_model">modèle de Huff</a> (David Huff, 1963). L'exposant 2 sur le temps est une valeur courante dans les études, pas une mesure faite ici.</p>
<h3>Limites</h3>
<p class="note" style="font-size:15px;color:var(--ink)">L'exposant du temps est une convention : une enquête auprès des habitants permettra de le régler. La taille d'un pôle est un compte d'équipements, pas une mesure de leurs prix ou de leur qualité. Le modèle ignore les déplacements contraints, comme le travail ou l'école, qui décident d'une partie des achats.</p>
<p class="note">Sources : Insee, Base permanente des équipements 2025 et gammes d'équipements 2025 ; Base Adresse Nationale ; geo.api.gouv.fr (population, centre des communes) ; temps de trajet en voiture calculés avec OSRM sur le réseau routier OpenStreetMap au 5 décembre 2026 (date de l'extrait téléchargé).</p>
<script>
document.querySelectorAll('.emp .choix button').forEach(function(b){{
  b.addEventListener('click',function(){{
    document.querySelectorAll('.emp .choix button').forEach(function(x){{x.setAttribute('aria-pressed','false')}});
    b.setAttribute('aria-pressed','true');
    document.getElementById('emp-img').src='emprise_'+b.dataset.f+'.png';
  }});
}});
</script>
</section>
"""


def main():
    r = calcul()
    PAGE.mkdir(exist_ok=True)
    graphiques(r)
    carte(r)
    phr = phrases(r)
    (RESULTATS / "emprise_section.html").write_text(section(r, phr), encoding="utf-8")
    print("\n".join(phr))
    print(f"\nÉcrits : {', '.join(f.name for f in [FICHIER_EMPRISE_ADR, FICHIER_EMPRISE_CD, FICHIER_SENSIBILITE, FICHIER_RATTRAPAGE, FICHIER_POLES] if f.exists())},"
          " carte_emprise.html, emprise_section.html ; page/emprise_*.png. "
          "Relancer 06_page.py pour mettre la page à jour.")


if __name__ == "__main__":
    if sys.argv[1:] == ["candidats"]:
        candidats()
    else:
        main()
