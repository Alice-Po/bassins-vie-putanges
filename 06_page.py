"""Étape 6 (facultative) — Page de consultation des résultats.

Assemble dans page/ une page web autonome : graphique de synthèse, phrases,
carte interactive (iframe) et tableau coloré.
À lancer après 05_cartes.py.
"""
import html
import shutil

import pandas as pd

from config import RACINE, RESULTATS

PAGE = RACINE / "page"
e = html.escape


def encre(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return "#fff" if .2126 * r + .7152 * g + .0722 * b < .45 else "#191919"


def main():
    PAGE.mkdir(exist_ok=True)
    shutil.copy(RESULTATS / "carte_bassins_de_vie.html", PAGE / "carte.html")
    shutil.copy(RESULTATS / "synthese_par_commune_deleguee.png", PAGE / "synthese.png")
    syn = pd.read_csv(RESULTATS / "synthese_cd_besoin.csv")
    tab = pd.read_csv(RESULTATS / "tableau_destinations.csv", index_col=0)
    pal = dict(pd.read_csv(RESULTATS / "palette.csv")[["destination", "couleur"]].values)
    phr = [l for l in (RESULTATS / "phrases_restitution.md").read_text(encoding="utf-8")
           .splitlines() if l.startswith("Pour")]

    dest = syn.pivot(index="besoin", columns="commune_deleguee",
                     values="destination_majoritaire")
    tete = "".join(f"<th>{e(c)}</th>" for c in tab.columns)
    lignes = ""
    for b in tab.index:
        cases = ""
        for c in tab.columns:
            col = pal.get(dest.at[b, c], "#9e9e9e")
            cases += f'<td style="background:{col};color:{encre(col)}">{e(str(tab.at[b, c]))}</td>'
        lignes += f"<tr><th>{e(b)}</th>{cases}</tr>"

    def pastille(c):
        return f'<i style="background:{c}"></i>'
    vus, leg = set(), ""
    for d, c in pal.items():
        if c in vus and c != "#9e9e9e":
            continue
        if c == "#9e9e9e":
            continue
        vus.add(c)
        leg += f"<span>{pastille(c)}{e(d)}</span>"
    leg += f"<span>{pastille('#9e9e9e')}Autres communes</span>"

    li = "".join(f"<li>{e(p)}</li>" for p in phr)

    page = (RACINE / "modeles" / "page.html").read_text(encoding="utf-8")
    for k, v in {"{{PHRASES}}": li, "{{LEGENDE}}": leg, "{{TETE}}": tete,
                 "{{LIGNES}}": lignes}.items():
        page = page.replace(k, v)
    (PAGE / "index.html").write_text(page, encoding="utf-8")
    print(f"Écrit : {PAGE / 'index.html'}")


if __name__ == "__main__":
    main()
