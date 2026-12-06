"""Étape 5 — Cartes et tableaux de restitution (brouillons).

Produit dans resultats/ :
  carte_bassins_de_vie.html          carte interactive, une couche par besoin
  synthese_par_commune_deleguee.png  graphique de synthèse (4 catégories)
  tableau_destinations.xlsx          tableau des destinations, cases colorées
  palette.csv                        couleur de chaque commune de destination
  phrases_restitution.md             une phrase par commune déléguée (règle 1)
"""

import folium
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402

from config import (BESOINS, CHEF_LIEU, COMMUNES_REPERES, FICHIER_ADRESSES,  # noqa: E402
                    FICHIER_AFFECTATION, FICHIER_DUREES, FICHIER_EQUIPEMENTS,
                    FICHIER_FAMILLES, FICHIER_POLE, FICHIER_SYNTHESE, FICHIER_TABLEAU,
                    NOM_COMMUNE, RESULTATS)

BOURG = CHEF_LIEU[1]
NOM_BOURG = "le bourg de Putanges"

# Palette catégorielle de référence (8 teintes, ordre fixe validé pour le
# daltonisme). Le bourg prend toujours la 1re ; les autres communes déléguées
# prennent le bleu clair « autre commune déléguée » du graphique ; les
# communes extérieures se partagent les 7 teintes restantes (COMMUNES_REPERES
# d'abord, même si elles ne sont l'équipement le plus proche d'aucune adresse, puis destinations majoritaires, puis les plus fréquentes) ; le reste
# est regroupé en gris « autres communes ».
TEINTES = ["#257de0", "#f47230", "#00b894", "#f2a600",
           "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
GRIS_AUTRES = "#9e9e9e"
BLEU_AUTRE_CD = "#9dc8f7"
AUTRES = "Autres communes"

# Graphique : gamme de bleus ordonnée (dans Putanges-le-Lac) + gris (ailleurs).
CATEGORIES = {
    "sur place": ("Dans la commune déléguée de l'adresse", "#0e3d7e"),
    "bourg": (f"Dans le bourg ({BOURG})", "#257de0"),
    "autre commune déléguée": (f"Dans une autre commune déléguée de {NOM_COMMUNE}", "#9dc8f7"),
    "hors commune": (f"Hors de {NOM_COMMUNE} (autre commune)", "#8a8a8a"),
}
TEXTE, TEXTE_2 = "#191919", "#666666"


def construire_palette(aff, syn, adr):
    freq = aff["destination"].value_counts()
    victoires = syn["destination_majoritaire"].value_counts()
    cds = set(adr["commune_deleguee"])
    def cle(d):
        return (d != BOURG, d not in cds, d not in COMMUNES_REPERES,
                -victoires.get(d, 0), -freq.get(d, 0))
    ordre = sorted(set(freq.index) | set(COMMUNES_REPERES), key=cle)
    palette, libres = {}, iter(TEINTES[1:])
    for d in ordre:
        if d == BOURG:
            palette[d] = TEINTES[0]
        elif d in cds:
            palette[d] = BLEU_AUTRE_CD
        else:
            palette[d] = next(libres, GRIS_AUTRES)
    pal = pd.DataFrame({"destination": ordre,
                        "couleur": [palette[d] for d in ordre],
                        "couples_adresse_besoin": [int(freq.get(d, 0)) for d in ordre]})
    pal.to_csv(RESULTATS / "palette.csv", index=False)
    return palette, ordre


# --- Carte interactive ----------------------------------------------------------
def carte(aff, adr, palette, ordre, reperes):
    centre = [adr["lat"].mean(), adr["lon"].mean()]
    m = folium.Map(location=centre, zoom_start=12, tiles="OpenStreetMap",
                   control_scale=True)
    premier = True
    for besoin in BESOINS:
        g = aff[aff["besoin"] == besoin]
        if g.empty:
            continue
        couche = folium.FeatureGroup(name=besoin, overlay=True, show=premier)
        premier = False
        # Adresses : petits points colorés par destination.
        feats = [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [r.lon_adresse, r.lat_adresse]},
            "properties": {"c": palette[r.destination],
                           "info": f"{r.commune_deleguee} → {r.destination}, "
                                   f"{r.minutes:.0f} min ({r.nom_equipement})"},
        } for r in g.itertuples()]
        folium.GeoJson(
            {"type": "FeatureCollection", "features": feats},
            marker=folium.CircleMarker(radius=3, weight=0.5, fill=True, fill_opacity=0.9),
            style_function=lambda f: {"fillColor": f["properties"]["c"], "color": "#ffffff",
                                      "weight": 0.5, "fillOpacity": 0.9},
            tooltip=folium.GeoJsonTooltip(fields=["info"], labels=False),
        ).add_to(couche)
        # Équipements retenus : gros points cerclés de noir.
        eqs = (g.groupby(["id_equipement", "nom_equipement", "destination",
                          "lon_equipement", "lat_equipement"])
                .agg(adresses=("id_adresse", "size"), minutes=("minutes", "median"))
                .reset_index())
        for r in eqs.itertuples():
            folium.CircleMarker(
                location=[r.lat_equipement, r.lon_equipement], radius=8,
                color="#000000", weight=2, fill=True, fill_color=palette[r.destination],
                fill_opacity=1,
                tooltip=(f"<b>{besoin}</b> : {r.nom_equipement}<br>{r.destination}"
                         f"<br>équipement le plus proche pour {r.adresses} adresse(s), "
                         f"médiane {r.minutes:.0f} min"),
            ).add_to(couche)
        # Communes repères : leur équipement le plus proche de la commune pour ce
        # besoin, s'il n'est pas déjà retenu par des adresses.
        for r in reperes[(reperes["besoin"] == besoin)
                         & ~reperes["id"].isin(eqs["id_equipement"])].itertuples():
            folium.CircleMarker(
                location=[r.lat, r.lon], radius=8, color="#000000", weight=2, fill=True,
                fill_color=palette.get(r.commune, GRIS_AUTRES), fill_opacity=1,
                tooltip=(f"<b>{besoin}</b> : {r.nom}<br>{r.commune}<br>n'est l'équipement "
                         f"le plus proche d'aucune adresse de {NOM_COMMUNE}"),
            ).add_to(couche)
        couche.add_to(m)

    # Noms des communes déléguées, au centre de leurs adresses.
    noms = folium.FeatureGroup(name="Noms des communes déléguées", show=True)
    for cd, g in adr.groupby("commune_deleguee"):
        folium.Marker(
            [g["lat"].median(), g["lon"].median()],
            icon=folium.DivIcon(icon_size=(160, 20), icon_anchor=(80, 10), html=(
                f'<div style="font:600 12px sans-serif;color:{TEXTE};text-align:center;'
                f'text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff">{cd}</div>')),
        ).add_to(noms)
    noms.add_to(m)

    # Cadrage initial : toutes les adresses et les équipements des communes repères.
    lats = list(adr["lat"]) + list(reperes["lat"])
    lons = list(adr["lon"]) + list(reperes["lon"])
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]],
                 padding_top_left=(290, 30), padding_bottom_right=(300, 30))
    folium.LayerControl(collapsed=False, position="topright").add_to(m)

    # Légende : couleur de chaque commune de destination, identique sur toutes les couches.
    lignes = [d for d in ordre if palette[d] != GRIS_AUTRES]
    items = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;border-radius:6px;'
        f'background:{palette[d]};margin-right:6px;vertical-align:-1px"></span>{d}</div>'
        for d in lignes)
    reste = [d for d in ordre if palette[d] == GRIS_AUTRES]
    if reste:
        items += (f'<div title="{", ".join(reste)}"><span style="display:inline-block;'
                  f'width:12px;height:12px;border-radius:6px;background:{GRIS_AUTRES};'
                  f'margin-right:6px;vertical-align:-1px"></span>{AUTRES} '
                  f'<span style="color:{TEXTE_2}">({len(reste)})</span></div>')
    legende = f"""
    <div style="position:fixed;bottom:48px;left:12px;z-index:9999;background:#fff;
         padding:10px 12px;border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.25);
         font:12px/1.6 sans-serif;color:{TEXTE}">
      <div style="font-weight:600;margin-bottom:4px">Commune de l'équipement le plus proche</div>
      {items}
      <div style="color:{TEXTE_2};margin-top:6px;max-width:230px">Petits points : adresses.
      Gros points cerclés : équipements. Survoler pour le détail.</div>
    </div>"""
    m.get_root().html.add_child(folium.Element(legende))
    f = RESULTATS / "carte_bassins_de_vie.html"
    m.save(f)
    return f


# --- Graphique de synthèse --------------------------------------------------------
def graphique(syn, pole):
    cols = {c: f"part_{c.replace(' ', '_')}" for c in CATEGORIES}
    parts = syn.groupby("commune_deleguee")[list(cols.values())].mean()
    parts.columns = list(CATEGORIES)
    # Tri : de la plus tournée vers Putanges-le-Lac à la plus tournée vers l'extérieur.
    parts = parts.sort_values("hors commune", ascending=False)
    med = pole.set_index("commune_deleguee")["minutes_mediane"]
    nadr = pole.set_index("commune_deleguee")["adresses"]

    fig, ax = plt.subplots(figsize=(10, 6.2), dpi=200)
    gauche = np.zeros(len(parts))
    y = np.arange(len(parts))
    for cat, (lib, coul) in CATEGORIES.items():
        v = parts[cat].to_numpy() * 100
        ax.barh(y, v, left=gauche, height=0.62, color=coul, label=lib,
                edgecolor="#ffffff", linewidth=2)
        gauche += v
    for i, (cd, r) in enumerate(parts.iterrows()):
        ax.text(101.5, i, f"{r['hors commune'] * 100:.0f} % hors de\n{NOM_COMMUNE}",
                va="center", ha="left", fontsize=9, color=TEXTE)
    etiquettes = [f"{cd}\n{nadr.get(cd, 0)} adresses · {med.get(cd, np.nan):.0f} min (médiane)"
                  for cd in parts.index]
    ax.set_yticks(y, etiquettes, fontsize=9, color=TEXTE)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100], ["0 %", "25 %", "50 %", "75 %", "100 %"],
                  fontsize=8, color=TEXTE_2)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.xaxis.grid(True, color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    nb = syn["besoin"].nunique()
    ax.set_title(f"Où se trouve l'équipement le plus proche de chaque adresse ?\n"
                 f"Part moyenne des adresses, sur {nb} besoins du quotidien",
                 loc="left", fontsize=12, color=TEXTE, fontweight="bold")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.07), ncol=2, frameon=False,
              fontsize=9, handlelength=1.2, labelcolor=TEXTE, columnspacing=2.5)
    fig.text(0.22, 0.075, f"Lecture : pour les habitants du bourg ({BOURG}), « dans la "
             f"commune déléguée de l'adresse » signifie dans le bourg lui-même.",
             fontsize=8, color=TEXTE_2)
    fig.text(0.01, 0.005, "Sources : Insee, BPE 2025, corrections locales ; BAN ; "
             "temps de trajet routiers OSRM sur OpenStreetMap.",
             fontsize=7, color=TEXTE_2)
    fig.subplots_adjust(left=0.22, right=0.84, top=0.86, bottom=0.22)
    f = RESULTATS / "synthese_par_commune_deleguee.png"
    fig.savefig(f, facecolor="#ffffff")
    plt.close(fig)
    return f


# --- Tableau coloré ---------------------------------------------------------------
def texte_lisible(hexa):
    r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "FFFFFF" if lum < 0.45 else "191919"


def tableau(syn, palette, pole):
    tab = pd.read_csv(FICHIER_TABLEAU, index_col=0)
    f = RESULTATS / "tableau_destinations.xlsx"
    tab.to_excel(f, sheet_name="Destinations")
    dest = syn.pivot(index="besoin", columns="commune_deleguee",
                     values="destination_majoritaire").reindex(index=tab.index,
                                                               columns=tab.columns)
    nadr = pole.set_index("commune_deleguee")["adresses"]
    wb = load_workbook(f)
    ws = wb.active
    for j, col in enumerate(tab.columns, start=2):
        ws.cell(1, j).value = f"{col}\n({nadr.get(col, 0)} adresses)"
        ws.cell(1, j).alignment = Alignment(wrap_text=True, vertical="center",
                                            horizontal="center")
        ws.column_dimensions[ws.cell(1, j).column_letter].width = 22
        for i, besoin in enumerate(tab.index, start=2):
            d = dest.at[besoin, col]
            c = ws.cell(i, j)
            if pd.isna(d):
                continue
            coul = palette.get(d, GRIS_AUTRES)
            c.fill = PatternFill("solid", fgColor=coul.lstrip("#"))
            c.font = Font(color=texte_lisible(coul), size=9)
            c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.column_dimensions["A"].width = 22
    ws.freeze_panes = "B2"
    # Feuille par famille de besoins.
    fam = pd.read_csv(FICHIER_FAMILLES)
    wf = wb.create_sheet("Familles", 0)
    familles = list(dict.fromkeys(fam["famille"]))
    n = fam.groupby("famille")["besoins"].first()
    wf.append([f"Besoins dont l'équipement le plus proche est dans {NOM_COMMUNE}"])
    wf.append(["Commune déléguée", "Adresses"] + [f"{x} ({n[x]})" for x in familles])
    for cd, g in fam.groupby("commune_deleguee", sort=False):
        g = g.set_index("famille")
        wf.append([cd, int(g["adresses"].iloc[0])]
                  + [f"{g.at[x, 'dans_commune']} / {g.at[x, 'besoins']}" for x in familles])
    for c in wf[2]:
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="center")
    wf.column_dimensions["A"].width = 26
    for col in "CDEF":
        wf.column_dimensions[col].width = 18
    # Feuille palette, pour reprendre les mêmes couleurs ailleurs.
    wp = wb.create_sheet("Palette")
    wp.append(["Commune de destination", "Couleur"])
    for d, coul in palette.items():
        wp.append([d, coul])
        wp.cell(wp.max_row, 1).fill = PatternFill("solid", fgColor=coul.lstrip("#"))
        wp.cell(wp.max_row, 1).font = Font(color=texte_lisible(coul))
    wp.column_dimensions["A"].width = 32
    wb.save(f)
    return f


def de(nom):
    """« de Rabodanges », « des Rotours », « du Mesnil… », « de La Forêt-Auvray »."""
    if nom.startswith("Les "):
        return "des " + nom[4:]
    if nom.startswith("Le "):
        return "du " + nom[3:]
    return ("d'" if nom[0] in "AEIOUÉÈÂ" else "de ") + nom


def a(nom):
    """« à Rabodanges », « aux Rotours », « au Mesnil… », « à La Forêt-Auvray »."""
    if nom.startswith("Les "):
        return "aux " + nom[4:]
    if nom.startswith("Le "):
        return "au " + nom[3:]
    return "à " + nom


# --- Phrases (règle 1) --------------------------------------------------------------
def phrases(pole):
    lignes = [f"# {NOM_COMMUNE} : où se trouve l'équipement le plus proche ?", ""]
    for _, r in pole.iterrows():
        cd, nb = r["commune_deleguee"], r["besoins"]
        hors = r["besoins_couverts_hors_commune"]
        autre = r["besoins_couverts_autre_cd"]
        if cd == BOURG:
            p = (f"Pour les {r['adresses']} adresses du bourg ({BOURG}), l'équipement le plus proche est "
                 f"dans le bourg même pour {r['besoins_couverts_sur_place']} besoins sur {nb}, "
                 f"hors de {NOM_COMMUNE} pour {hors}.")
        else:
            p = (f"Pour les {r['adresses']} adresses {de(cd)}, l'équipement le plus proche est hors de "
                 f"{NOM_COMMUNE} pour {hors} besoins sur {nb}, dans le bourg ({BOURG}) pour "
                 f"{r['besoins_couverts_par_le_bourg']}"
                 + (f", dans une autre commune déléguée de {NOM_COMMUNE} pour {autre}"
                    if autre else "")
                 + f", {a(cd)} même pour {r['besoins_couverts_sur_place']}.")
        p += f" Temps médian : {r['minutes_mediane']:.0f} minutes."
        lignes += [p, ""]
    f = RESULTATS / "phrases_restitution.md"
    f.write_text("\n".join(lignes), encoding="utf-8")
    return f, lignes


def calculer_reperes():
    """Pour chaque besoin et chaque commune repère : l'équipement de cette commune
    le plus proche (temps médian) des adresses de la commune étudiée."""
    eq = pd.read_csv(FICHIER_EQUIPEMENTS)
    durees = np.load(FICHIER_DUREES).astype(float)
    lignes = []
    for besoin, codes in BESOINS.items():
        for nom in COMMUNES_REPERES:
            cols = np.flatnonzero((eq["commune"] == nom).to_numpy()
                                  & eq["type"].isin(codes).to_numpy())
            if cols.size == 0:
                continue
            j = cols[np.nanmedian(durees[:, cols], axis=0).argmin()]
            lignes.append({"besoin": besoin, "commune": nom, "id": eq.at[j, "id"],
                           "nom": eq.at[j, "nom"], "lat": eq.at[j, "lat"],
                           "lon": eq.at[j, "lon"]})
    return pd.DataFrame(lignes, columns=["besoin", "commune", "id", "nom", "lat", "lon"])


def main():
    adr = pd.read_csv(FICHIER_ADRESSES)
    aff = pd.read_csv(FICHIER_AFFECTATION)
    syn = pd.read_csv(FICHIER_SYNTHESE)
    pole = pd.read_csv(FICHIER_POLE)
    palette, ordre = construire_palette(aff, syn, adr)
    print("Palette (commune de destination -> couleur) :")
    for d in ordre:
        print(f"  {palette[d]}  {d}")
    reperes = calculer_reperes()
    sorties = [carte(aff, adr, palette, ordre, reperes), graphique(syn, pole),
               tableau(syn, palette, pole)]
    f, lignes = phrases(pole)
    sorties += [f, RESULTATS / "palette.csv"]
    print()
    print("\n".join(lignes[2:]))
    print("Écrits :")
    for s in sorties:
        print(f"  {s}  ({s.stat().st_size / 1024:.0f} Ko)")


if __name__ == "__main__":
    main()
