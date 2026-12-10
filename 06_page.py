"""Étape 6 (facultative) — Site de consultation des résultats, en deux onglets.

Assemble dans page/ un site statique aux couleurs de la charte de Putanges-le-Lac :
  - index.html          « Cartographie des équipements » (étapes 4 et 5) ;
  - effet-de-masse.html « Effet de masse des grandes villes » (étape 7, si elle a tourné).
Gabarit commun : modeles/gabarit.html et modeles/style.css ; contenu de chaque onglet :
modeles/equipements.html et modeles/effet_de_masse.html.
À lancer après 05_cartes.py (et 07_emprise.py pour le second onglet).
"""
import datetime
import html
import json
import shutil

import pandas as pd

from config import FAMILLES, NOM_COMMUNE, RACINE, RESULTATS, TYPES, TYPES_LOCAUX

PAGE = RACINE / "page"
MODELES = RACINE / "modeles"
GRIS = "#9e9e9e"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
e = html.escape


def encre(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return "#fff" if .2126 * r + .7152 * g + .0722 * b < .45 else "#191919"


def liste(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " et " + xs[-1]


def remplir(modele, valeurs):
    for k, v in valeurs.items():
        modele = modele.replace("{{" + k + "}}", str(v))
    if "{{" in modele:
        i = modele.index("{{")
        raise ValueError(f"Champ non rempli dans le modèle : {modele[i:i + 40]}")
    return modele


def page(fichier, onglet, titre, description, contenu):
    j = datetime.date.today()
    actif = ' aria-current="page"'
    texte = remplir((MODELES / "gabarit.html").read_text(encoding="utf-8"), {
        "TITRE_ONGLET": e(titre), "DESCRIPTION": e(description),
        "DATE": f"{j.day} {MOIS[j.month - 1]} {j.year}",
        "ACTIF_EQUIPEMENTS": actif if onglet == "equipements" else "",
        "ACTIF_MASSE": actif if onglet == "masse" else "",
        "CONTENU": contenu,
    })
    (PAGE / fichier).write_text(texte, encoding="utf-8")
    print(f"Écrit : {PAGE / fichier}")


def corrections():
    """Une phrase qui décrit la couche locale (data/equipements_locaux.csv)."""
    f = RACINE / "data" / "equipements_locaux.csv"
    if not f.exists():
        return "aucune à ce stade."
    lib = {**TYPES, **TYPES_LOCAUX}
    loc = pd.read_csv(f, dtype=str)
    morceaux = [f"{n} compté comme {lib.get(t, t).lower()}" for n, t in
                loc[(loc["action"] == "ajouter") & (loc["type"] != "MARCHE")][["nom", "type"]].values]
    retires = loc.loc[loc["action"] == "supprimer", "nom"].tolist()
    if retires:
        s = "s" if len(retires) > 1 else ""
        morceaux.append(f"{liste(retires)}, fermé{s}, retiré{s}")
    marches = loc.loc[(loc["action"] == "ajouter") & (loc["type"] == "MARCHE"), "nom"].tolist()
    if marches:
        lieux = [m.replace("Marché de ", "").replace("Marché d'", "") for m in marches]
        morceaux.append(f"{len(marches)} marchés ajoutés ({', '.join(lieux)}), car la base de "
                        "l'Insee ne recense pas les marchés ; leur emplacement exact reste à "
                        "confirmer")
    return e(" ; ".join(morceaux) + ".")


def onglet_equipements():
    for src, dst in [("carte_bassins_de_vie.html", "carte.html"),
                     ("synthese_par_commune_deleguee.png", "synthese.png"),
                     ("tableau_destinations.xlsx", "tableau_destinations.xlsx")]:
        shutil.copy(RESULTATS / src, PAGE / dst)
    syn = pd.read_csv(RESULTATS / "synthese_cd_besoin.csv")
    tab = pd.read_csv(RESULTATS / "tableau_destinations.csv", index_col=0)
    pal = dict(pd.read_csv(RESULTATS / "palette.csv")[["destination", "couleur"]].values)
    phr = [l for l in (RESULTATS / "phrases_restitution.md").read_text(encoding="utf-8")
           .splitlines() if l.startswith("Pour")]

    pole = pd.read_csv(RESULTATS / "pole_theorique.csv")
    nadr = pole.set_index("commune_deleguee")["adresses"]
    dest = syn.pivot(index="besoin", columns="commune_deleguee",
                     values="destination_majoritaire")
    part = syn.pivot(index="besoin", columns="commune_deleguee", values="part_majoritaire")
    tete = "".join(f'<th>{e(c)}<small>{nadr[c]} adresses</small></th>' for c in tab.columns)
    lignes = ""
    for b in tab.index:
        cases = ""
        for c in tab.columns:
            col = pal.get(dest.at[b, c], GRIS)
            n = round(part.at[b, c] * nadr[c])
            cases += (f'<td style="background:{col};color:{encre(col)}" '
                      f'title="{n} adresses sur {nadr[c]}">{e(str(tab.at[b, c]))}</td>')
        lignes += f"<tr><th>{e(b)}</th>{cases}</tr>"

    # Tableau par famille : besoins dont l'équipement le plus proche est dans la commune.
    fam = pd.read_csv(RESULTATS / "familles_cd.csv")
    nfam = fam.groupby("famille")["besoins"].first()
    fam_tete = ("<th>Commune déléguée</th><th class=n>Adresses</th>"
                + "".join(f"<th class=n>{e(f)}<small>{nfam[f]} besoins</small></th>"
                          for f in FAMILLES))
    fam_lignes = ""
    for cd, g in fam.groupby("commune_deleguee", sort=False):
        g = g.set_index("famille")
        cases = ""
        for f in FAMILLES:
            k, n = int(g.at[f, "dans_commune"]), int(g.at[f, "besoins"])
            # Fond : du blanc (0) au bleu du bourg (tous les besoins dans la commune).
            t = k / n
            rgb = [round(255 + (v - 255) * t) for v in (0x25, 0x7d, 0xe0)]
            col = "#%02x%02x%02x" % tuple(rgb)
            hors = g.at[f, "besoins_hors_commune"]
            info = f"Hors de {NOM_COMMUNE} : {hors}" if isinstance(hors, str) and hors else \
                f"Tous dans {NOM_COMMUNE}"
            cases += (f'<td class=n style="background:{col};color:{encre(col)}" '
                      f'title="{e(info)}">{k} / {n}</td>')
        fam_lignes += (f"<tr><th>{e(cd)}</th><td class=n>{int(g['adresses'].iloc[0])}</td>"
                       f"{cases}</tr>")
    familles_liste = "".join(
        f"<dt>{e(f)}</dt><dd>{e(', '.join([bs[0]] + [b.lower() for b in bs[1:]]))}.</dd>"
        for f, bs in FAMILLES.items())

    def pastille(c):
        return f'<i style="background:{c}"></i>'
    vus, leg = set(), ""
    for d, c in pal.items():
        if c in vus or c == GRIS:
            continue
        vus.add(c)
        leg += f"<span>{pastille(c)}{e(d)}</span>"
    leg += f"<span>{pastille(GRIS)}Autres communes</span>"

    contenu = remplir((MODELES / "equipements.html").read_text(encoding="utf-8"), {
        "NB_ADRESSES": f"{int(nadr.sum()):,}".replace(",", " "),
        "PHRASES": "".join(f"<li>{e(p)}</li>" for p in phr),
        "LEGENDE": leg, "TETE": tete, "LIGNES": lignes,
        "FAM_TETE": fam_tete, "FAM_LIGNES": fam_lignes, "FAMILLES_LISTE": familles_liste,
        "CORRECTIONS": corrections(),
    })
    page("index.html", "equipements", "Cartographie des équipements",
         "Où se trouve l'équipement le plus proche de chaque adresse de Putanges-le-Lac, "
         "pour 20 besoins du quotidien.", contenu)


def onglet_masse():
    f = RESULTATS / "emprise_fragments.json"
    if not f.exists():
        print("Pas de résultats de l'étape 7 (emprise_fragments.json) : onglet « Effet de "
              "masse » non écrit. Lancer 07_emprise.py puis relancer ce script.")
        return
    shutil.copy(RESULTATS / "carte_emprise.html", PAGE / "carte_emprise.html")
    contenu = remplir((MODELES / "effet_de_masse.html").read_text(encoding="utf-8"),
                      json.loads(f.read_text(encoding="utf-8")))
    page("effet-de-masse.html", "masse", "Effet de masse des grandes villes",
         "Entre les villes autour de Putanges-le-Lac, laquelle attire le plus chaque adresse, "
         "selon un modèle qui tient compte de leur taille et du temps de trajet.", contenu)


def main():
    PAGE.mkdir(exist_ok=True)
    shutil.copy(MODELES / "style.css", PAGE / "style.css")
    shutil.copy(MODELES / "logo_putanges.jpg", PAGE / "logo.jpg")
    onglet_equipements()
    onglet_masse()


if __name__ == "__main__":
    main()
