"""Réglages communs aux cartes folium du site (étapes 5 et 7).

- légende repliable (ouverte sur ordinateur, fermée sur téléphone) ;
- liste des couches réduite à une icône sur téléphone ;
- cadrage sur les adresses, avec des marges qui tiennent compte de la légende et de la
  liste sur ordinateur, et des marges réduites sur téléphone ;
- le choix du fond de carte (une seule option) n'est pas affiché dans la liste.
"""
import json

import folium

PETIT_ECRAN = 640  # largeur, en pixels, sous laquelle on considère un téléphone

CSS = """
<style>
.leaflet-control-layers-base,.leaflet-control-layers-separator{display:none}
.leaflet-control-layers-expanded{max-height:calc(100vh - 40px);overflow-y:auto}
details.legende{position:fixed;bottom:56px;left:10px;z-index:1000;background:#fff;
  padding:8px 12px;border-radius:6px;box-shadow:0 1px 4px rgba(0,0,0,.25);
  font:12px/1.6 sans-serif;color:#191919;max-width:270px}
details.legende summary{font-weight:600;cursor:pointer}
details.legende[open] summary{margin-bottom:4px}
details.legende .aide{color:#666;margin-top:6px}
@media (max-width:640px){
  details.legende{bottom:52px;left:6px;max-width:75vw;max-height:55vh;overflow:auto}
}
</style>"""


def legende(m, titre, contenu, aide):
    """Légende en bas à gauche, repliable."""
    m.get_root().html.add_child(folium.Element(
        CSS + f'<details class="legende" open><summary>{titre}</summary>{contenu}'
              f'<div class="aide">{aide}</div></details>'))


def cadrer(m, lats, lons, marge_gauche=280, marge_droite=300):
    """Cadre la carte sur les points donnés ; sur téléphone, replie la liste et la légende."""
    bornes = [[min(lats), min(lons)], [max(lats), max(lons)]]
    m.fit_bounds(bornes, padding_top_left=(marge_gauche, 20),
                 padding_bottom_right=(marge_droite, 20))
    controle = folium.LayerControl(collapsed=False, position="topright").add_to(m)
    c, carte = controle.get_name(), m.get_name()
    m.get_root().html.add_child(folium.Element(f"""
<script>
window.addEventListener('load', function () {{
  if (window.innerWidth >= {PETIT_ECRAN}) return;
  // Téléphone : liste des couches derrière une icône, légende fermée, marges réduites.
  {c}.options.collapsed = true; {c}.remove(); {c}.addTo({carte});
  document.querySelectorAll('details.legende').forEach(function (d) {{ d.open = false; }});
  {carte}.fitBounds({json.dumps(bornes)}, {{padding: [12, 12]}});
}});
</script>"""))
    return controle
