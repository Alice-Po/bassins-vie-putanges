"""Étape 6 (facultative) — Page de consultation des résultats.

Assemble dans page/ une page web autonome : graphique de synthèse, phrases,
carte interactive (iframe) et tableau coloré.
À lancer après 05_cartes.py.
"""
import html
import shutil

import pandas as pd

from config import FAMILLES, NOM_COMMUNE, RACINE, RESULTATS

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
            col = pal.get(dest.at[b, c], "#9e9e9e")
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
                 "{{LIGNES}}": lignes,
                 "{{FAM_TETE}}": fam_tete, "{{FAM_LIGNES}}": fam_lignes,
                 "{{EMPRISE}}": (RESULTATS / "emprise_section.html").read_text(encoding="utf-8")
                 if (RESULTATS / "emprise_section.html").exists() else ""}.items():
        page = page.replace(k, v)
    (PAGE / "index.html").write_text(page, encoding="utf-8")
    print(f"Écrit : {PAGE / 'index.html'}")


if __name__ == "__main__":
    main()
