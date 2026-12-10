# Bassins de vie des communes déléguées de Putanges-le-Lac

Pour chaque adresse de Putanges-le-Lac (Orne, code Insee 61339) et pour chacun de
20 besoins du quotidien, la chaîne cherche l'équipement le plus proche **par la
route**. Elle résume ensuite le résultat par commune déléguée : où se trouve
l'équipement le plus proche (dans le village, dans le bourg de Putanges, ailleurs
dans la commune, hors de la commune) et quel est le pôle théorique de chaque
commune déléguée.

C'est la règle que l'Insee applique pour délimiter ses bassins de vie (l'équipement
le plus proche par la route), appliquée ici aux communes déléguées.
**Ce calcul décrit où sont les équipements, pas où vont les gens.**

- État : chaîne complète relancée le 6 décembre 2026 avec une couche locale de 8 lignes.
- Résultats : dossier `resultats/`. Page de consultation privée sur claude.ai,
  « Où se trouvent les équipements les plus proches des habitants de
  Putanges-le-Lac ? » (titre volontairement neutre : document de travail pour
  réfléchir, pas pour convaincre).
- Points à faire avant toute diffusion : section [Contrôles](#contrôles-à-faire-avant-de-montrer-quoi-que-ce-soit).
- Texte à reprendre dans le livrable : section [Limites](#limites-à-écrire-noir-sur-blanc-dans-le-livrable).

---

## Sommaire

1. [Installation](#installation)
2. [Données](#données)
3. [La chaîne, étape par étape](#la-chaîne-étape-par-étape)
4. [Paramètres (`config.py`)](#paramètres-configpy)
5. [La couche locale](#la-couche-locale-dataequipements_locauxcsv)
6. [Fichiers produits](#fichiers-produits)
7. [Écarts au guide d'origine](#écarts-au-guide-dorigine)
8. [Contrôles à faire avant de montrer quoi que ce soit](#contrôles-à-faire-avant-de-montrer-quoi-que-ce-soit)
9. [Pièges connus](#pièges-connus)
10. [Limites à écrire noir sur blanc dans le livrable](#limites-à-écrire-noir-sur-blanc-dans-le-livrable)
11. [Premiers résultats (5 décembre 2026)](#premiers-résultats-5-décembre-2026)
12. [Étape 7 : l'effet de masse des villes (modèle de Huff)](#étape-7--leffet-de-masse-des-villes-modèle-de-huff)

---

## Installation

Il faut Python 3.11 ou plus récent, Docker, environ 2 Go de disque (la BPE
décompressée en occupe 1,5) et 4 Go de mémoire libre pour préparer le réseau
routier.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` contient pandas, numpy, scipy, pyproj, requests, folium,
matplotlib, openpyxl (tableau Excel coloré) et osmnx (utilisé seulement pour le
contrôle OSM facultatif, qui installe aussi geopandas).

Arborescence :

```
bassins_vie_cd/
├── README.md                 ce document
├── config.py                 paramètres communs à tous les scripts
├── 01_adresses.py            adresses BAN et commune déléguée
├── 02_equipements.py         équipements BPE + couche locale
├── 03_osrm_matrice.py        matrice des temps de trajet routiers (OSRM)
├── 04_affectation.py         équipement le plus proche et indicateurs
├── 05_cartes.py              carte, graphique, tableau coloré, phrases
├── 06_page.py                site de consultation, deux onglets (facultatif)
├── 07_emprise.py             effet de masse des villes (modèle de Huff)
├── outils_carte.py           réglages communs aux deux cartes (légende, téléphone)
├── modeles/                  gabarit du site, contenu des onglets, style, logo
├── vercel.json               mise en ligne du dossier page/ sur Vercel
├── requirements.txt
├── data/
│   ├── adresses-61.csv.gz            BAN, Orne
│   ├── bpe.csv                       BPE 2025, fichier-détail (France entière)
│   ├── nomenclature_bpe/             liste hiérarchisée, TYPEQU_2025.csv, variables
│   ├── equipements_locaux.csv        couche locale (en-tête seul pour l'instant)
│   └── equipements_locaux_EXEMPLE.csv
├── osrm/                     extrait OSM et réseau routier préparé
├── page/                     site publié (produit par 06_page.py)
└── resultats/                tout ce que produisent les scripts
```

## Données

| Fichier | Source | Version utilisée | Remarque |
|---|---|---|---|
| `data/adresses-61.csv.gz` | [Base Adresse Nationale](https://adresse.data.gouv.fr/data/ban/adresses/latest/csv/), fichier du département 61 | téléchargée le 5/12/2026 | 6,5 Mo, séparateur `;`, mise à jour en continu |
| `data/bpe.csv` | [Insee, BPE 2025, fichier-détail des équipements](https://www.insee.fr/fr/statistiques/8217525) (`BPE25.zip`) | **millésime 2025**, état au 1er janvier 2025, fichier publié le 2/12/2026 | 1,5 Go décompressé, 2,9 millions de lignes, séparateur `;` |
| `data/nomenclature_bpe/` | [Insee, documentation BPE 2025](https://www.insee.fr/fr/statistiques/8217525) | 2025 | `TYPEQU_2025.csv` (235 codes), liste hiérarchisée, dictionnaire des variables |
| `osrm/basse-normandie-latest.osm.pbf` | [OpenStreetMap France, extrait Basse-Normandie](https://download.openstreetmap.fr/extracts/europe/france/) | réseau routier OSM au 5 décembre 2026, date de l'extrait (somme MD5 vérifiée) | 165 Mo. Le guide prévoyait Geofabrik, injoignable depuis l'environnement de calcul : le contenu est le même |
| noms de communes | [geo.api.gouv.fr](https://geo.api.gouv.fr) | à chaque exécution de l'étape 2 | gardés dans `data/noms_communes.json` ; si l'API ne répond pas, noms du dernier appel réussi (sinon codes Insee) |

**Date de référence à écrire dans le livrable : BPE au 1er janvier 2025.**

## La chaîne, étape par étape

Chaque script lit les sorties du précédent ; tout se relance dans l'ordre en
quelques minutes, une fois le réseau routier préparé.

| Étape | Commande | Durée constatée | Ce qu'elle fait |
|---|---|---|---|
| 1 | `python 01_adresses.py` | 2 s | Garde les 1 698 adresses BAN de 61339, lit la commune déléguée dans `nom_ancienne_commune`, complète les manquantes, dédoublonne par position. |
| 2 | `python 02_equipements.py` | 17 s | Lit la BPE par morceaux de 200 000 lignes (départements 14 et 61, codes de `TYPES`), marque les équipements mal géolocalisés, garde ceux à moins de 30 km de la commune, nomme les communes, situe ceux de Putanges-le-Lac dans leur commune déléguée, applique la couche locale. |
| 3 | voir ci-dessous, puis `python 03_osrm_matrice.py` | réseau : 40 s ; matrice : 2 min 40 | Temps et distances routiers de chaque adresse vers chaque équipement (1 698 × 2 408). |
| 4 | `python 04_affectation.py` | 1 s | Équipement le plus proche par adresse et par besoin, destinations majoritaires, flux, pôle théorique. |
| 5 | `python 05_cartes.py` | 4 s | Carte interactive, graphique de synthèse, tableau Excel coloré, phrases de restitution. |
| 6 | `python 06_page.py` | 1 s | Facultatif : site de consultation dans `page/`, deux onglets (voir « Le site »). |

### Étape 3 : le serveur OSRM

Préparation du réseau, une fois (à refaire si l'on rafraîchit l'extrait OSM) :

```bash
cd osrm
docker run --rm -t -v "${PWD}:/data" osrm/osrm-backend osrm-extract -p /opt/car.lua /data/basse-normandie-latest.osm.pbf
docker run --rm -t -v "${PWD}:/data" osrm/osrm-backend osrm-partition /data/basse-normandie-latest.osrm
docker run --rm -t -v "${PWD}:/data" osrm/osrm-backend osrm-customize /data/basse-normandie-latest.osrm
```

Lancement du serveur, à chaque séance de calcul :

```bash
docker run -d --name osrm -p 5000:5000 -v "${PWD}:/data" osrm/osrm-backend osrm-routed --algorithm mld --max-table-size 2000 /data/basse-normandie-latest.osrm
```

Test (la réponse doit contenir `"code":"Ok"` et un nom de rue ; ici « Rue du Docteur Prodhomme ») :

```bash
curl "http://localhost:5000/nearest/v1/driving/-0.248,48.763"
```

Arrêt et relance : `docker stop osrm`, puis `docker start osrm`.

L'image utilisée est `osrm/osrm-backend` (Docker Hub, OSRM 5.26). Celle du guide,
`ghcr.io/project-osrm/osrm-backend`, s'utilise de la même façon. Le profil
`car.lua` donne les vitesses réglementaires OSM, sans trafic.

### Le site (`06_page.py`, dossier `modeles/`)

Deux onglets, aux couleurs de la charte graphique de Putanges-le-Lac (bleu
#2f4375, vert #0e8282, pêche, vert clair ; Nunito pour le texte, Open Sans pour
les titres) :

- `index.html`, **Cartographie des équipements** (étapes 4 et 5) ;
- `effet-de-masse.html`, **Effet de masse des grandes villes** (étape 7 ; l'onglet
  n'est pas écrit si l'étape 7 n'a pas tourné).

Chaque onglet suit le même ordre : titre-question, introduction courte, mode
d'emploi, **la carte** (bouton « Plein écran » ; sur iPhone, où le plein écran
d'une page n'existe pas, le bouton ouvre la carte seule), un encadré « Comment
… » sous la carte, puis « Pour aller plus loin » : des accordéons fermés, chacun
avec son propre encadré de méthode et de partis pris.

| Fichier | Rôle |
|---|---|
| `modeles/gabarit.html` | en-tête (logo), onglets, pied de page, script du plein écran |
| `modeles/equipements.html` | contenu de l'onglet 1 ; champs `{{…}}` remplis par `06_page.py` |
| `modeles/effet_de_masse.html` | contenu de l'onglet 2 ; champs remplis avec `resultats/emprise_fragments.json` (écrit par `07_emprise.py`) |
| `modeles/style.css`, `modeles/logo_putanges.jpg` | copiés dans `page/` |
| `outils_carte.py` | légende repliable et liste des couches réduite à une icône sur téléphone, pour les deux cartes |

Les textes fixes se corrigent dans les modèles ; les textes qui dépendent des
résultats (phrases, tableaux, liste des corrections locales) sont produits par les
scripts. `06_page.py` s'arrête si un champ `{{…}}` reste vide.

Version précédente du site (une seule page) : branche `avant-onglets` sur GitHub,
commit b4aaba8.

### Mise en ligne (GitHub et Vercel)

Le dossier `page/` est un site statique autonome. `vercel.json` demande à Vercel
de le servir tel quel, sans étape de construction. Après chaque mise à jour :
relancer `05_cartes.py` (et `07_emprise.py`) puis `06_page.py`, valider (commit)
et pousser ; Vercel republie à chaque poussée sur la branche principale.

Première mise en ligne : sur vercel.com, « Add New… > Project », importer le
dépôt GitHub, laisser les réglages par défaut (Vercel lit `vercel.json`), puis
« Deploy ».

## Paramètres (`config.py`)

| Paramètre | Valeur | Rôle |
|---|---|---|
| `CODE_COMMUNE`, `NOM_COMMUNE` | `61339`, Putanges-le-Lac | commune étudiée |
| `CHEF_LIEU` | (`61339`, Putanges-Pont-Écrepin) | le bourg ; repli pour les adresses sans commune déléguée et sans voisine à moins de 300 m |
| `DEPARTEMENTS` | 14, 61 | départements lus dans la BPE |
| `TYPES` | 25 codes TYPEQU | équipements retenus, vérifiés contre `TYPEQU_2025.csv` |
| `TYPES_LOCAUX` | `B203` Dépôt de pain, `MARCHE` Marché | types admis seulement dans la couche locale (absents de la BPE 2025) |
| `RAYON_KM` | 30 | rayon, à vol d'oiseau depuis l'adresse la plus proche de la commune |
| `QUALITE_XY_MAUVAISE` | `M`, `_U` | qualité de géolocalisation BPE jugée mauvaise |
| `DIST_LOCALE_KM` | 2 | distance de recherche des lignes `supprimer` et `deplacer` |
| `LOT_ADRESSES`, `LOT_EQUIPEMENTS` | 100, 200 | taille des requêtes OSRM |
| `BESOINS` | 20 besoins | un besoin regroupe un ou plusieurs codes équivalents |
| `COMMUNES_REPERES` | Flers, Pont-d'Ouilly, Argentan | communes toujours rendues visibles comme les autres communes de destination : couleur réservée dans la légende, et sur chaque couche de la carte leur équipement le plus proche de la commune, même s'il n'est retenu par aucune adresse |

Les 20 besoins et leurs codes :

| Besoin | Codes BPE 2025 | | Besoin | Codes BPE 2025 |
|---|---|---|---|---|
| Boulangerie | B207 (+ B203 local) | | Coiffure | A501 |
| Épicerie, supérette | B202, B201 | | Médecin généraliste | D265 |
| Supermarché | B105, B104 | | Infirmier | D281 |
| Boucherie | B204 | | Pharmacie | D307 |
| Poste | A206 bureau, A208 agence, A207 relais | | Kinésithérapeute | D279 |
| Banque | A203 | | Dentiste | D277 |
| France services | A128 | | Accueil jeune enfant | D502 |
| Station-service | B316 | | École maternelle | C107, C108 |
| Garage | A301 | | École élémentaire | C109, C108 |
| Marché | MARCHE (couche locale) | | Collège | C201 |

Le guide d'origine ne fixait pas la liste : celle-ci est une proposition, à
discuter. Tout changement de `TYPES` ou de `BESOINS` impose de relancer les
étapes 2, 3 et 4 (la matrice dépend de la liste des équipements).

## La couche locale (`data/equipements_locaux.csv`)

Une ligne par équipement **et par fonction**, colonnes :
`action,type,nom,commune_insee,lon,lat,source,date_maj,commentaire`.
Coordonnées en degrés décimaux, longitude puis latitude, point décimal (les
relever en cliquant sur OpenStreetMap ou Géoportail).

| action | effet | équipement visé |
|---|---|---|
| `ajouter` | crée un équipement du type indiqué aux coordonnées données | sans objet |
| `supprimer` | retire un équipement BPE fermé | l'équipement BPE du même type le plus proche des coordonnées, à moins de 2 km |
| `deplacer` | corrige la position d'un équipement BPE | idem ; les coordonnées deviennent sa nouvelle position |

Un commerce multiservices prend une ligne par fonction (épicerie B202, dépôt de
pain B203, restauration A504…). `equipements_locaux_EXEMPLE.csv` montre la forme ;
ses lignes sont fictives. Le script affiche, pour chaque ligne, l'équipement
qu'il a effectivement supprimé ou déplacé, et la distance : à relire. Les lignes
dont le type ou l'action sont inconnus, ou les coordonnées illisibles, sont
ignorées avec un message. Une ligne `supprimer` ou `deplacer` qui vise un type
non retenu dans `TYPES` (par exemple un commerce codé B210) est gardée pour la
traçabilité et signalée « sans effet » : elle figure dans la liste des
corrections, sans changer le calcul.

**La couche locale couvre aussi les communes voisines dans le rayon** : un
commerce fermé à Briouze ou ouvert à Rabodanges change autant le résultat qu'un
commerce du bourg.

## Fichiers produits

| Fichier | Étape | Contenu |
|---|---|---|
| `adresses.csv` | 1 | une ligne par adresse : commune déléguée, coordonnées GPS et Lambert 93 |
| `equipements.csv` | 2 | équipements retenus : type, nom, adresse, commune, commune déléguée, qualité de géolocalisation, drapeau `mal_geoloc`, origine (BPE, local, BPE déplacé) |
| `02_equipements.log` | 2 | sortie de la dernière exécution : comptes par code, liste des équipements de la commune, équipements mal géolocalisés |
| `durees_min.npy`, `distances_km.npy` | 3 | matrices adresses × équipements, dans l'ordre des lignes des deux CSV |
| `osrm_recalages.csv` | 3 | points à plus de 500 m du réseau routier |
| `affectation_adresses.csv` | 4 | une ligne par adresse × besoin : équipement retenu, destination, catégorie, minutes, km |
| `synthese_cd_besoin.csv` | 4 | une ligne par commune déléguée × besoin : destination majoritaire et sa part, parts par catégorie, temps médian |
| `tableau_destinations.csv` | 4 | besoins × communes déléguées, destination majoritaire et sa part |
| `flux_cd.csv` | 4 | commune déléguée → destination : nombre de besoins, flux pondéré par les adresses |
| `pole_theorique.csv` | 4 | une ligne par commune déléguée : besoins couverts sur place, par le bourg, hors commune ; pôle théorique ; temps médians ; phrase |
| `carte_bassins_de_vie.html` | 5 | carte interactive, une couche par besoin (connexion internet requise pour le fond de plan) |
| `synthese_par_commune_deleguee.png` | 5 | graphique de synthèse |
| `tableau_destinations.xlsx` | 5 | tableau des destinations coloré, onglet palette |
| `phrases_restitution.md` | 5 | les neuf phrases de première page |
| `palette.csv` | 5 | couleur de chaque commune de destination, à reprendre partout |

## Écarts au guide d'origine

Choix faits en construisant la chaîne, à connaître pour la défendre :

1. **Adresses sans commune déléguée (étape 1).** Le guide les attribuait au bourg.
   Les 7 adresses concernées sont en réalité à La Fresnaye-au-Sauvage (5),
   La Forêt-Auvray (1) et Rabodanges (1), à une trentaine de mètres d'adresses
   renseignées. Le script les attribue donc à la commune déléguée majoritaire de
   leurs 5 voisines les plus proches ; le bourg ne sert que si aucune voisine
   n'est à moins de 300 m.
2. **Millésime BPE 2025**, et non 2024 : c'est le dernier publié. La
   nomenclature compte 235 types, et non 209. **B203 « dépôt de pain » n'existe
   plus** : il est gardé comme type de la couche locale. **Il n'y a plus de code
   « école en RPI »** (c'est devenu une variable de l'école) : l'école primaire
   C108 compte pour les deux besoins écoles.
3. **Liste des besoins** : 19 proposés faute de liste dans le guide, plus le marché
   (ajouté le 6/12). Les marchés n'existent pas dans la BPE : ils ne viennent que de
   la couche locale, qui n'en recense que cinq (Putanges, Falaise, Briouze, Athis, Ségrie-Fontaine).
   Ségrie-Fontaine et Athis sont deux communes déléguées d'Athis-Val de Rouvre :
   les tableaux, qui raisonnent par commune, affichent « Athis-Val de Rouvre » ;
   l'infobulle de la carte donne le nom du marché.
4. **Équipement « mal géolocalisé »** : qualité `M` ou `_U`, ou erreur de
   position de 500 m ou plus, ou position tirée au hasard dans la commune
   (`QUALITE_GEOLOC = 33`).
5. **Extrait OSM pris sur le miroir OpenStreetMap France**, et **image Docker
   OSRM prise sur Docker Hub**, car Geofabrik et ghcr.io étaient injoignables
   depuis l'environnement de calcul.
6. **Palette : 8 couleurs pour 18 communes de destination.** Au-delà de 8, les
   couleurs ne se distinguent plus (daltonisme compris). Le bourg est en bleu ;
   les autres communes déléguées (ici Ménil-Jean) prennent le bleu clair
   « autre commune déléguée » du graphique ; les 7 couleurs restantes vont aux
   communes extérieures : d'abord les communes repères (Pont-d'Ouilly, Flers, Argentan),
   puis celles qui sont destination majoritaire quelque part, puis les plus
   fréquentes. Les autres sont en gris « autres communes ».
   **Conséquence à connaître :** Flers et Argentan ne sont l'équipement le plus
   proche d'aucune adresse (mieux équipés, mais toujours plus loin qu'une autre
   commune) ; ils occupent pourtant chacun une couleur. Saint-Pierre-du-Bû
   (boucherie du bourg, des Rotours et de Rabodanges), Bazoches-au-Houlme (école
   et poste de Rabodanges), Lougé-sur-Maire et Ménil-Hermei, qui sont destination
   majoritaire quelque part, passent donc en gris ; leur nom reste écrit en
   toutes lettres dans le tableau. Retirer une commune de `COMMUNES_REPERES` rend
   sa couleur à la suivante (Saint-Pierre-du-Bû, puis Bazoches-au-Houlme).
   À égalité (Flers et Argentan ne sont la destination d'aucune adresse), l'ordre
   est alphabétique : sans cela, les deux couleurs s'échangeaient d'un lancement à
   l'autre, sur les deux cartes (corrigé le 10/12).
7. **Le contrôle OSM (`02b_controle_osm.py`) n'est pas écrit.** osmnx est installé ;
   à faire si l'on veut une seconde source pour relire les équipements.

---

## Contrôles à faire avant de montrer quoi que ce soit

Le résultat sera lu par des élus qui ont intérêt à le contester. État au
5 décembre 2026 :

- [x] **Les neuf communes déléguées ont un nombre d'adresses plausible (étape 1).**
  1 698 adresses au total (fourchette attendue : 1 500 à 2 000), de 59
  (Sainte-Croix-sur-Orne) à 676 (Putanges-Pont-Écrepin). Aucun doublon de position.
- [x] **Chaque code de `TYPES` existe dans la nomenclature 2025 et renvoie un nombre
  plausible (étape 2).** Aucun code à zéro. Dans le rayon : 154 boulangeries,
  150 médecins, 61 pharmacies, 38 supermarchés, 32 collèges. C'est plus que les
  ordres de grandeur du guide (« une dizaine de pharmacies »), parce que 30 km
  englobent Flers, Argentan, Falaise et La Ferté-Macé.
- [ ] **La liste des équipements de Putanges-le-Lac est relue par les maires délégués ;
  la couche locale couvre aussi les communes voisines dans le rayon (étape 2).**
  **À faire.** La BPE place 28 des 29 équipements de la commune dans le bourg
  (le 29e est une coiffeuse à Ménil-Jean). Points à faire confirmer en priorité :
  - le bourg n'aurait **ni épicerie, ni supermarché, ni boucherie, ni
    station-service, ni accueil du jeune enfant**. Si l'un d'eux existe, il change
    le résultat de presque toutes les communes déléguées. **Premier cas trouvé
    (6/12)** : le U Utile, route d'Argentan, est dans la BPE sous la raison
    sociale DISTRICOLLET, mais codé B210 « autres commerces alimentaires », un
    code qu'aucun besoin ne retient. Il est donc absent du calcul : à reclasser
    dans la couche locale : **reclassé supérette (B201), ce n'est pas un
    supermarché** (précision du 6/12). L'Épicerie du Lac, aussi codée B210, a fermé : notée
    dans la couche locale ;
  - aucun commerce multiservices n'est recensé dans les villages ;
  - le cabinet du Dr Castel (rue de la Roche) est mal géolocalisé : position à
    corriger par une ligne `deplacer`, ou à laisser en le disant ;
  - 105 équipements mal géolocalisés au total dans le rayon, dont un seul dans la
    commune : ceux des communes voisines les plus souvent retenues (Briouze,
    Sainte-Honorine-la-Guillaume, Athis-Val de Rouvre) sont à regarder.
- [~] **Deux ou trois temps de trajet connus sont retrouvés à deux minutes près
  (étape 3).** **À confirmer par quelqu'un qui fait les trajets.** Temps médians
  calculés jusqu'à la pharmacie du bourg : Les Rotours 5,8 min (4,5 km),
  La Fresnaye-au-Sauvage 6,6 min (5,3 km), Rabodanges 9,7 min (7,0 km),
  La Forêt-Auvray 16,1 min (14,5 km). Aucun couple non routable ; 9 adresses en
  fond d'impasse sont à plus de 500 m du réseau OSM : leur trajet part du point de route le plus proche (liste dans `osrm_recalages.csv`).
- [x] **Putanges-Pont-Écrepin est « sur place » pour presque tous ses besoins, et ses
  voisines à cinq minutes sont « bourg » pour presque tout (étape 4).** Avec la
  couche locale, le bourg couvre 16 de ses 20 besoins ; Les Rotours,
  Sainte-Croix-sur-Orne, Ménil-Jean et La Fresnaye-au-Sauvage, à 6 à 8 minutes,
  vont au bourg pour 15 ou 16 besoins sur 20. Pour le bourg et ces quatre
  voisines, les 4 besoins hors commune sont les mêmes : supermarché, boucherie,
  station-service, accueil du jeune enfant. (BPE seule, 5/12 : 14 besoins sur 19,
  l'épicerie en plus hors commune.)
- [x] **Le résultat de La Forêt-Auvray est le même, à peu de chose près, avec et sans
  la couche locale.** **Fait le 6/12 : la conclusion change d'un besoin.** Sans
  couche locale (19 besoins, sans les marchés) : 10 besoins hors commune, 9 au
  bourg. Avec la couche locale (U Utile en supérette, 20 besoins avec les
  marchés) : 11 hors commune, 9 au bourg ; l'épicerie passe de l'extérieur au
  U Utile, et le marché le plus proche est celui de Ségrie-Fontaine (Athis-Val
  de Rouvre, 90 % des adresses, 10 min de temps médian). Le pôle théorique reste
  le bourg dans les deux cas. **Résultat montré : avec la couche locale**,
  parce que le U Utile existe et que la BPE l'avait seulement mal classé (B210). Le dire dans le livrable : pour La Forêt-Auvray et
  Saint-Aubert-sur-Orne, le partage entre le bourg et l'extérieur tient à un
  besoin.

Contrôle supplémentaire, fait : **le rayon de 30 km suffit pour tous les besoins.**
L'équipement retenu le plus lointain est à 15 km à vol d'oiseau (supermarché ;
accueil du jeune enfant 14 km, dentiste 14 km), donc loin de la limite. Aucun
besoin ne renvoie « aucun équipement ».

## Pièges connus

| Piège | Effet | Parade | Ici |
|---|---|---|---|
| Équipement anonymisé ou mal géolocalisé dans la BPE | placé au mauvais endroit, parfois au centre de la commune | liste en fin d'étape 2, action `deplacer` | 1 dans la commune, 105 dans le rayon |
| Commerce multiservices classé sous une seule activité | pain, bar, restauration invisibles | une ligne par fonction dans la couche locale | aucun recensé : à vérifier avec les maires délégués |
| Rayon de 30 km trop court pour un besoin rare (collège, gare, supermarché) | « aucun équipement », ou plus proche artificiellement lointain | monter `RAYON_KM` pour ce calcul | non : maximum constaté 15 km |
| École déterminée par la carte scolaire, pas par la distance | la destination théorique peut différer de la réelle | le dire, et comparer aux inscriptions scolaires connues de la mairie | à faire : Rabodanges est rattachée en théorie à Bazoches-au-Houlme, La Forêt-Auvray, Chênedouit et Saint-Aubert-sur-Orne à Sainte-Honorine-la-Guillaume |
| Adresse = bâtiment, pas habitant | une ferme isolée pèse autant qu'une maison du bourg ; résidences secondaires comptées | le dire ; pondération Filosofi en option | non pondéré |
| Millésime BPE en retard de 12 à 18 mois | un commerce fermé reste, un nouveau manque | date de référence écrite dans le livrable ; couche locale | BPE au 1er janvier 2025 |
| Vitesses OSM sans trafic ni saison | temps légèrement optimistes | sans effet sur les comparaisons, qui sont relatives | — |
| Commerce alimentaire codé B210 « autres commerces alimentaires » | supérette ou épicerie invisible dans le calcul | relire les B210 de la commune et des voisines ; reclasser dans la couche locale | U Utile de Putanges (DISTRICOLLET) |
| Codes BPE qui changent d'un millésime à l'autre | un code faux renvoie zéro équipement | comparer `TYPES` à `TYPEQU_AAAA.csv` ; l'étape 2 signale les zéros | B203 et RPI disparus en 2025 |
| Une seule adresse d'exercice pour plusieurs professionnels | médecin, infirmier et kiné donnent exactement les mêmes parts | le dire : c'est la maison de santé (9 rue de la Forge) qui joue | parts identiques pour ces trois besoins |

## Limites à écrire noir sur blanc dans le livrable

Les trois phrases, exactement, à placer dans le livrable (millésime rempli) :

1. « Ce calcul dit où se trouve l'équipement le plus proche de chaque adresse, par
   la route. Il ne dit pas où les habitants vont réellement : c'est l'hypothèse que
   l'Insee retient pour ses bassins de vie, faute de données de fréquentation. »
2. « Les équipements viennent de la base de l'Insee au 1er janvier 2025, complétée
   et corrigée par les maires délégués (liste en annexe). Les commerces
   multiservices et les cafés y sont moins bien recensés que les écoles ou les
   pharmacies. »
3. « Chaque adresse compte pour une, qu'elle soit habitée à l'année ou non. »

La phrase 2 n'est vraie qu'une fois la couche locale remplie et relue. Tant
qu'elle est vide, écrire : « Les équipements viennent de la base de l'Insee au
1er janvier 2025, sans correction locale à ce stade. »

**Ce que le résultat ne permet pas de dire.** Il ne mesure ni l'attachement des
habitants à leur bourg, ni la qualité des équipements, ni l'effet d'un futur
investissement. Il ne remplace pas l'enquête ; il la précède et lui donne quelque
chose à confirmer ou à contredire.

Méthode en cinq lignes, pour le livrable : « Même règle que l'Insee pour ses
bassins de vie (l'équipement le plus proche par la route), appliquée à l'échelle
des communes déléguées ; données BPE au 1er janvier 2025, corrigées localement
(liste en annexe) ; adresses de la Base Adresse Nationale ; temps de trajet en
voiture calculés sur le réseau routier OpenStreetMap. » Ajouter un renvoi à la
note méthodologique de l'Insee sur les bassins de vie.

---

## Résultats (10 décembre 2026)

**Provisoires** : BPE 2025 corrigée par une couche locale de 9 lignes (U Utile
reclassé supérette ; Épicerie du Lac et Cinq de Trèfle fermés, sans effet sur le
calcul ; cinq marchés ; station-service du 36 avenue du 18 Juin au bourg, absente
de la BPE, ajoutée le 10/12). Rien n'a encore été relu par les maires délégués.

| Commune déléguée | Adresses | Sur place | Bourg | Autre CD | Hors commune | Pôle théorique | Temps médian |
|---|---:|---:|---:|---:|---:|---|---:|
| Putanges-Pont-Écrepin | 676 | 17 | – | 0 | 3 | Briouze (2) | 2 min |
| Les Rotours | 105 | 0 | 17 | 0 | 3 | bourg | 7 min |
| Sainte-Croix-sur-Orne | 59 | 0 | 17 | 0 | 3 | bourg | 8 min |
| La Fresnaye-au-Sauvage | 158 | 0 | 16 | 1 | 3 | bourg | 6 min |
| Ménil-Jean | 89 | 1 | 16 | 0 | 3 | bourg | 8 min |
| Rabodanges | 153 | 0 | 13 | 0 | 7 | bourg | 10 min |
| La Forêt-Auvray | 204 | 0 | 10 | 0 | 10 | bourg | 14 min |
| Saint-Aubert-sur-Orne | 111 | 0 | 11 | 0 | 9 | bourg | 12 min |
| Chênedouit | 143 | 0 | 7 | 0 | 13 | bourg (7, contre 6 à Briouze ; Briouze avant le 10/12) | 9 min |

Nombre de besoins sur 20, selon la destination majoritaire des adresses.
Temps médian : sur toutes les adresses et tous les besoins.

**Par famille de besoins** (`resultats/familles_cd.csv`, en tête de la page et
première feuille du xlsx) : nombre de besoins dont l'équipement le plus proche
est dans Putanges-le-Lac. Les familles sont définies dans `FAMILLES`
(`config.py`). Le compte brut sur 20 donne autant de poids à chaque besoin, donc
la santé (5 besoins, presque toujours au bourg) pèse le quart du total ; le
tableau par famille corrige cet effet.

| Commune déléguée | Adresses | Santé (5) | Enfance et école (4) | Commerces du quotidien (8) | Services et démarches (3) |
|---|---:|---:|---:|---:|---:|
| Putanges-Pont-Écrepin | 676 | 5 | 3 | 6 | 3 |
| Les Rotours | 105 | 5 | 3 | 6 | 3 |
| Sainte-Croix-sur-Orne | 59 | 5 | 3 | 6 | 3 |
| La Fresnaye-au-Sauvage | 158 | 5 | 3 | 6 | 3 |
| Ménil-Jean | 89 | 5 | 3 | 6 | 3 |
| Rabodanges | 153 | 5 | 1 | 5 | 2 |
| Saint-Aubert-sur-Orne | 111 | 5 | 1 | 3 | 2 |
| La Forêt-Auvray | 204 | 5 | 1 | 2 | 2 |
| Chênedouit | 143 | 4 | 0 | 1 | 2 |

Enfance et école : accueil du jeune enfant, école maternelle, école
élémentaire, collège. Commerces du quotidien : boulangerie, épicerie,
supermarché, boucherie, marché, station-service, garage, coiffure. Services et
démarches : poste, banque, France services.

Le nombre d'adresses de chaque commune déléguée est affiché partout (graphique,
phrases, en-têtes des tableaux) : une part de 52 % sur 143 adresses ne se lit pas
comme 100 % sur 153.

- Le marché de Putanges est le plus proche pour toutes les communes déléguées
  sauf Chênedouit (Briouze, 55 % des adresses) et La Forêt-Auvray (Ségrie-Fontaine,
  90 %). Ségrie-Fontaine est aussi le plus proche pour 23 % des adresses de
  Saint-Aubert-sur-Orne.
- Le U Utile, compté en supérette, rend l'épicerie la plus proche dans le bourg
  pour six communes déléguées.
- Le supermarché le plus proche est hors commune partout : Briouze pour la
  plupart des communes déléguées, Falaise pour Les Rotours (59 % des adresses)
  et Rabodanges (75 %). Depuis le bourg : 14 min de temps médian.
- Pour le bourg et ses voisines proches, restent hors commune : supermarché,
  boucherie, accueil du jeune enfant (la station-service est au bourg depuis
  l'ajout du 10/12).
- Chênedouit reste tourné vers l'extérieur ; Briouze est son pôle théorique
  (7 besoins contre 6 au bourg).

Historique : BPE seule (5/12) : le bourg couvrait 14 besoins sur 19 sur place,
La Forêt-Auvray et Saint-Aubert-sur-Orne 9 au bourg et 10 hors commune.
Avec le U Utile (6/12, 19 besoins) : La Forêt-Auvray 10 au bourg, 9 hors commune.
U Utile compté à tort aussi en supermarché (6/12, 20 besoins) : le bourg couvrait
17 besoins sur place, La Forêt-Auvray 11 au bourg et 9 hors commune ; corrigé le
même jour (supérette seulement).

---

## Étape 7 : l'effet de masse des villes (modèle de Huff)

**État (6/12) : publié sur le site** (section « L'effet de masse des villes
autour de Putanges-le-Lac », en bas de la page).

Le calcul des étapes 1 à 6 retient l'équipement le plus proche. L'étape 7 partage
la fréquentation de chaque adresse entre des pôles selon leur taille A et le temps
de trajet t : P(i,j) = (A_j^α / t_ij^β) / Σ_k (A_k^α / t_ik^β), avec α = 1 et β = 2
(conventions, `config_emprise.py`). Temps plancher : 2 minutes.

```bash
python 07_emprise.py candidats   # liste des pôles candidats -> resultats/poles_candidats.csv
python 07_emprise.py             # modèle, avec les pôles de data/poles.csv
python 06_page.py                # écrit l'onglet « Effet de masse des grandes villes »
```

- **Pôles retenus : Flers, Argentan, Falaise** (`data/poles.csv`, décision du 6/12).
  Une première version à 17 pôles (critère : moins de 45 min et au moins 18 types
  de la gamme intermédiaire Insee, plus la liste de départ) faisait apparaître un
  duel entre Caen et sa banlieue (2 000 équipements de santé, 938 commerces) et le
  bourg, qui ne correspond pas à la réalité locale : le bourg et Caen sont
  écartés. La question devient : entre les trois villes moyennes, laquelle attire
  chaque adresse ? Les parts se lisent entre ces trois villes seulement. La liste
  des candidats reste produite par `07_emprise.py candidats` ; la version à 17
  pôles est dans l'historique git.
- **Sans le bourg dans la liste**, le script ne calcule ni indice d'emprise ni
  facteur de rattrapage (`facteur_rattrapage.csv` n'est pas écrit) ; il les
  calcule de nouveau si le bourg est remis en première ligne de `data/poles.csv`.
- **Point visé** : centre de la commune (geo.api.gouv.fr), surchargeable par les
  colonnes `lon`, `lat`.
- **Taille** : nombre d'équipements BPE de la commune par domaine (commerces B,
  santé et action sociale D, sports-loisirs-culture F, services aux particuliers A ; écoles exclues),
  ou population municipale. Flers 173 commerces, Argentan 128, Falaise 105.
- **Familles affichées sur le site** : leur contenu (sortes d'équipements et
  exemples) est décrit dans `FAMILLES_DETAIL` (`config_emprise.py`) ; la santé
  s'appelle « Santé et action sociale », parce que le domaine D de la BPE compte
  aussi l'accueil des personnes âgées, des jeunes enfants et des personnes
  handicapées.
- **Sorties** (`resultats/`) : `emprise_adresses.csv`, `emprise_cd.csv`,
  `emprise_sensibilite.csv` (β de 1,5 à 3, plus 5 et 10 en contrôle), `poles.csv`,
  `carte_emprise.html`, `emprise_fragments.json` (textes et tableaux de l'onglet) ;
  graphiques `page/emprise_*.png`.
- **Calibration** : déposer `data/enquete_frequentation.csv` (colonnes
  `commune_deleguee, pole, part_declaree`, modèle dans
  `data/enquete_frequentation_EXEMPLE.csv`) ; β est cherché de 0,5 à 5 par pas de
  0,1 (`resultats/emprise_calibration.csv`). Testé sur des données fictives tirées
  de β = 2,6 avec 2 points de bruit : β retrouvé = 2,6.

Résultat (commerces, β = 2) : Flers est le premier pôle de Chênedouit, La
Forêt-Auvray, Saint-Aubert-sur-Orne et Sainte-Croix-sur-Orne (de justesse :
37 % contre 35 % à Falaise) ; Falaise celui du bourg, des Rotours et de
Rabodanges ; Argentan celui de Ménil-Jean et de La Fresnaye-au-Sauvage. Sur 20
variantes (5 mesures de taille × 4 valeurs de β), le premier pôle ne change jamais
pour Ménil-Jean, La Fresnaye-au-Sauvage et Rabodanges ; il hésite entre deux villes
ailleurs, entre trois à Saint-Aubert-sur-Orne.

Vérifications (6/12, version à trois pôles) :

- [x] Les probabilités somment à 1 par adresse (contrôlé dans le script).
- [x] **β grand → pôle le plus proche** : part des adresses dont le premier pôle est
  le plus proche, selon β : 50 à 98 % (1,5), 64 à 98 % (2), 73 à 99 % (3),
  82 à 99 % (5), 96 à 100 % (10). La population comme taille converge le plus
  lentement (Falaise a deux fois moins d'habitants que Flers ou Argentan).
- [~] **Temps La Forêt-Auvray** (adresse médiane, 55 route de Briouze) : Flers
  28,4 min (24,8 km), bourg 15,5 min (14,2 km). Plausibles ; à comparer à un
  calculateur d'itinéraire.
- [–] **Bourg et santé** : sans objet, le bourg n'est plus un pôle du modèle. (Dans
  la version à 17 pôles : 97 % des adresses du bourg l'avaient pour premier pôle
  de santé, 22 écarts à 5-8 min du centre allaient à Caen.)
