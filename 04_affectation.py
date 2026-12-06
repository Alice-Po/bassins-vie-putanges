"""Étape 4 — Affectation au plus proche et indicateurs par commune déléguée.

Pour chaque adresse et chaque besoin de BESOINS, retient l'équipement au temps
de trajet le plus court parmi tous les codes du besoin (règle de l'Insee), puis
agrège par commune déléguée : destination majoritaire, flux, pôle théorique.
"""
import numpy as np
import pandas as pd

from config import (BESOINS, CHEF_LIEU, CODE_COMMUNE, FAMILLES, FICHIER_ADRESSES,
                    FICHIER_AFFECTATION, FICHIER_DISTANCES, FICHIER_DUREES,
                    FICHIER_EQUIPEMENTS, FICHIER_FAMILLES, FICHIER_FLUX, FICHIER_POLE, FICHIER_SYNTHESE,
                    FICHIER_TABLEAU, NOM_COMMUNE)

BOURG = CHEF_LIEU[1]
CATEGORIES = ["sur place", "bourg", "autre commune déléguée", "hors commune"]


def categorie(cd_adresse, dest, dans_commune):
    if dans_commune and dest == cd_adresse:
        return "sur place"
    if dans_commune and dest == BOURG:
        return "bourg"
    if dans_commune:
        return "autre commune déléguée"
    return "hors commune"


def main():
    adr = pd.read_csv(FICHIER_ADRESSES)
    eq = pd.read_csv(FICHIER_EQUIPEMENTS, dtype={"depcom": str})
    durees = np.load(FICHIER_DUREES).astype(float)
    dist = np.load(FICHIER_DISTANCES).astype(float)
    if durees.shape != (len(adr), len(eq)):
        raise SystemExit("La matrice ne correspond pas aux fichiers adresses / "
                         "équipements : relancer 03_osrm_matrice.py.")

    eq_dans = (eq["depcom"] == CODE_COMMUNE).to_numpy()
    eq_dest = np.where(eq_dans, eq["commune_deleguee"].fillna(""), eq["commune"])
    cd_adr = adr["commune_deleguee"].to_numpy()

    # --- Affectation adresse x besoin -----------------------------------------
    lignes, absents = [], []
    for besoin, codes in BESOINS.items():
        cols = np.flatnonzero(eq["type"].isin(codes).to_numpy())
        if cols.size == 0:
            absents.append(besoin)
            continue
        sous = np.where(np.isnan(durees[:, cols]), np.inf, durees[:, cols])
        k = sous.argmin(axis=1)
        j = cols[k]
        minutes = sous[np.arange(len(adr)), k]
        ok = np.isfinite(minutes)
        if (~ok).any():
            print(f"  {besoin} : {(~ok).sum()} adresse(s) sans trajet possible")
        cats = [categorie(c, d, i) for c, d, i in zip(cd_adr, eq_dest[j], eq_dans[j])]
        lignes.append(pd.DataFrame({
            "id_adresse": adr["id"], "commune_deleguee": cd_adr, "besoin": besoin,
            "id_equipement": eq["id"].to_numpy()[j], "type": eq["type"].to_numpy()[j],
            "nom_equipement": eq["nom"].to_numpy()[j],
            "destination": eq_dest[j], "categorie": cats,
            "minutes": np.round(minutes, 1),
            "km": np.round(dist[np.arange(len(adr)), j], 1),
            "lon_adresse": adr["lon"], "lat_adresse": adr["lat"],
            "lon_equipement": eq["lon"].to_numpy()[j],
            "lat_equipement": eq["lat"].to_numpy()[j],
        })[ok])
    for b in absents:
        print(f"  ATTENTION « {b} » : aucun équipement dans le rayon "
              f"(code faux dans config.py, ou réellement absent)")
    aff = pd.concat(lignes, ignore_index=True)
    aff.to_csv(FICHIER_AFFECTATION, index=False)
    besoins = [b for b in BESOINS if b not in absents]
    nb = len(besoins)
    print(f"Affectation : {len(adr)} adresses x {nb} besoins -> {FICHIER_AFFECTATION.name}")

    # --- Synthèse commune déléguée x besoin -----------------------------------
    syn = []
    for (cd, besoin), g in aff.groupby(["commune_deleguee", "besoin"], sort=False):
        parts = g["destination"].value_counts(normalize=True)
        cat = g["categorie"].value_counts(normalize=True)
        dest = parts.index[0]
        syn.append({
            "commune_deleguee": cd, "besoin": besoin, "adresses": len(g),
            "destination_majoritaire": dest,
            "part_majoritaire": round(parts.iloc[0], 3),
            "categorie_majoritaire": categorie(cd, dest, dest in set(cd_adr)),
            **{f"part_{c.replace(' ', '_')}": round(cat.get(c, 0.0), 3)
               for c in CATEGORIES},
            "minutes_mediane": round(g["minutes"].median(), 1),
            "km_mediane": round(g["km"].median(), 1),
        })
    syn = pd.DataFrame(syn)
    syn["besoin"] = pd.Categorical(syn["besoin"], besoins, ordered=True)
    syn = syn.sort_values(["commune_deleguee", "besoin"])
    syn.to_csv(FICHIER_SYNTHESE, index=False)

    # --- Tableau à montrer : besoins x communes déléguées ---------------------
    syn["case"] = (syn["destination_majoritaire"] + " ("
                   + (syn["part_majoritaire"] * 100).round().astype(int).astype(str) + " %)")
    ordre_cd = [BOURG] + sorted(c for c in syn["commune_deleguee"].unique() if c != BOURG)
    tab = syn.pivot(index="besoin", columns="commune_deleguee", values="case")
    tab = tab.reindex(index=besoins, columns=ordre_cd)
    tab.to_csv(FICHIER_TABLEAU)

    # --- Flux : commune déléguée -> destination majoritaire -------------------
    n_adr = adr.groupby("commune_deleguee").size()
    flux = (syn.groupby(["commune_deleguee", "destination_majoritaire", "categorie_majoritaire"],
                        observed=True)
               .size().rename("besoins").reset_index()
               .rename(columns={"destination_majoritaire": "destination",
                                "categorie_majoritaire": "categorie"}))
    flux["adresses_cd"] = flux["commune_deleguee"].map(n_adr)
    flux["flux_pondere"] = flux["besoins"] * flux["adresses_cd"]
    # Pour information : couples adresse x besoin réellement dirigés vers la destination.
    brut = aff.groupby(["commune_deleguee", "destination"]).size().rename("couples_adresse_besoin")
    flux = flux.merge(brut, left_on=["commune_deleguee", "destination"],
                      right_index=True, how="left")
    flux = flux.sort_values(["commune_deleguee", "besoins"], ascending=[True, False])
    flux.to_csv(FICHIER_FLUX, index=False)

    # --- Pôle théorique par commune déléguée ----------------------------------
    poles = []
    for cd in ordre_cd:
        s = syn[syn["commune_deleguee"] == cd]
        c = s["categorie_majoritaire"].value_counts()
        ext = s[s["destination_majoritaire"] != cd]
        if ext.empty:
            pole, n_pole = cd, 0
        else:
            par_dest = (ext.groupby("destination_majoritaire")
                           .agg(besoins=("besoin", "size"), minutes=("minutes_mediane", "median"))
                           .sort_values(["besoins", "minutes"], ascending=[False, True]))
            n_pole = int(par_dest["besoins"].iloc[0])
            tete = list(par_dest.index[par_dest["besoins"] == n_pole])
            # Égalité : on l'écrit plutôt que de la trancher par le temps médian,
            # trop fragile (quelques secondes peuvent faire basculer le résultat).
            pole = tete[0] if len(tete) == 1 else " / ".join(tete) + " (ex aequo)"
        sur_place = int(c.get("sur place", 0))
        bourg = int(c.get("bourg", 0))
        autre = int(c.get("autre commune déléguée", 0))
        hors = int(c.get("hors commune", 0))
        g = aff[aff["commune_deleguee"] == cd]
        if cd == BOURG:
            phrase = (f"Sur {nb} besoins du quotidien, {sur_place} sont couverts dans le bourg "
                      f"même et {hors} hors de {NOM_COMMUNE}.")
        else:
            phrase = (f"Sur {nb} besoins du quotidien, l'équipement le plus proche est dans le "
                      f"bourg ({BOURG}) pour {bourg}, hors de {NOM_COMMUNE} pour {hors}"
                      + (f", dans une autre commune déléguée de {NOM_COMMUNE} pour {autre}"
                         if autre else "")
                      + f", et dans la commune déléguée elle-même pour {sur_place}.")
        poles.append({
            "commune_deleguee": cd, "adresses": int(n_adr.get(cd, 0)), "besoins": nb,
            "besoins_couverts_sur_place": sur_place,
            "besoins_couverts_par_le_bourg": bourg if cd != BOURG else sur_place,
            "besoins_couverts_autre_cd": autre,
            "besoins_couverts_hors_commune": hors,
            "pole_theorique": pole, "besoins_du_pole": n_pole,
            "minutes_mediane": round(g["minutes"].median(), 1),
            "minutes_mediane_vers_bourg": round(g.loc[g["destination"] == BOURG, "minutes"]
                                                .median(), 1),
            "phrase": phrase,
        })
    pole = pd.DataFrame(poles)
    pole.to_csv(FICHIER_POLE, index=False)

    # --- Par famille de besoins -----------------------------------------------
    rangés = [b for f in FAMILLES.values() for b in f]
    for b in besoins:
        if b not in rangés:
            print(f"  ATTENTION « {b} » n'est dans aucune famille (FAMILLES, config.py)")
    fam = []
    for cd in ordre_cd:
        s = syn[syn["commune_deleguee"] == cd].set_index("besoin")
        for f, liste in FAMILLES.items():
            liste = [b for b in liste if b in s.index]
            hors = [b for b in liste if s.at[b, "categorie_majoritaire"] == "hors commune"]
            fam.append({
                "commune_deleguee": cd, "adresses": int(n_adr.get(cd, 0)), "famille": f,
                "besoins": len(liste), "dans_commune": len(liste) - len(hors),
                "hors_commune": len(hors), "besoins_hors_commune": " ; ".join(hors),
            })
    fam = pd.DataFrame(fam)
    fam.to_csv(FICHIER_FAMILLES, index=False)

    # --- Affichage ------------------------------------------------------------
    print(f"\n{'Commune déléguée':<26}{'adr.':>5}{'sur pl.':>8}{'bourg':>6}{'autre':>6}"
          f"{'hors':>5}  {'pôle théorique':<26}{'méd.':>6}")
    for _, r in pole.iterrows():
        print(f"{r['commune_deleguee']:<26}{r['adresses']:>5}{r['besoins_couverts_sur_place']:>8}"
              f"{(r['besoins_couverts_par_le_bourg'] if r['commune_deleguee'] != BOURG else 0):>6}"
              f"{r['besoins_couverts_autre_cd']:>6}{r['besoins_couverts_hors_commune']:>5}  "
              f"{r['pole_theorique'] + ' (' + str(r['besoins_du_pole']) + ')':<26}"
              f"{r['minutes_mediane']:>5} min")
    print(f"\nPar famille (besoins dont l'équipement le plus proche est dans {NOM_COMMUNE}) :")
    t = fam.pivot(index="commune_deleguee", columns="famille", values="dans_commune")
    n = fam.groupby("famille")["besoins"].first()
    t = t.reindex(index=ordre_cd, columns=list(FAMILLES))
    print(t.astype(str).add(" / ").add(n.reindex(t.columns).astype(str).values).to_string())
    print()
    for _, r in pole.iterrows():
        print(f"{r['commune_deleguee']} : {r['phrase']}")
    print(f"\nÉcrits : {', '.join(f.name for f in [FICHIER_AFFECTATION, FICHIER_SYNTHESE, FICHIER_TABLEAU, FICHIER_FLUX, FICHIER_POLE, FICHIER_FAMILLES])}")


if __name__ == "__main__":
    main()
