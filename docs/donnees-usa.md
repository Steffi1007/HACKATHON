# Données pour les parkings américains

## Séquences intégrées

| Site d’étude | Source | Séquence utilisée | Usage |
|---|---|---|---|
| Supercircuits | [Démonstration BLK-HDPTZ12, Wikimedia Commons](https://commons.wikimedia.org/wiki/File:BLK-HDPTZ12_Security_Camera_Parking_Lot_Surveillance_Video.webm) | Premières 150 s, 1920 × 1080, 30 i/s | 14 zones tracées. La vue large et fixe précède les changements de zoom de la démonstration. Des véhicules entrent et sortent des places. |
| PNNL | [Parking Lot 2, University of Central Florida](https://www.crcv.ucf.edu/data/ParkingLOT/) | Séquence complète de 50 s, 1920 × 1080, 30 i/s | 13 zones tracées. Vue fixe et passages de piétons. Ce clip sert de contrôle pour les occlusions et les faux changements, avec peu de mouvement des voitures. |

Les extraits sont lus à la vitesse native des fichiers. Les sources consultées ne précisent ni les heures de captation ni les adresses exactes des deux scènes. Les plans couvrent uniquement les places annotées. Les entrées, la géométrie des voies et les dimensions physiques restent à relever avant de calculer des itinéraires. [Fond de carte Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/)

La carte affiche deux repères indicatifs. Austin correspond à l’adresse de Supercircuits documentée à l’époque de la vidéo. Richland correspond au campus principal du laboratoire qui a fourni la séquence PNNL. La fiche de chaque parking indique le repère utilisé et le statut du lieu de tournage. [Adresse de Supercircuits, registre du Texas](https://www.tdlr.texas.gov/TABS/Projects/EABPRJB1817327) · [Coordonnées du site d’Austin](https://realmo.com/property/11000-n-mo-pac-expy-austin-tx-78759/us82-2715385) · [Campus PNNL, annuaire officiel](https://www.pnnl.gov/contact) · [Coordonnées du campus principal, NTIA](https://www.ntia.gov/sites/default/files/2023-11/full_complete_manual_2023_revision_of_the_2021_edition.pdf#page=718)

ParkAI conserve deux horloges indépendantes. Le cycle parisien reste de 28,30 s. Le cycle américain dure 150 s et rejoue PNNL trois fois. Les polygones de caméra et les rangées affichées sont enregistrés dans [camera-us.json](../configs/camera-us.json).

## Reproduire les fichiers locaux

Télécharger la [vidéo d’origine Supercircuits](https://upload.wikimedia.org/wikipedia/commons/1/14/BLK-HDPTZ12_Security_Camera_Parking_Lot_Surveillance_Video.webm) et [PNNLParkingLot2.avi](https://www.crcv.ucf.edu/data/ParkingLOT/PNNLParkingLot2.avi) depuis les dépôts qui les distribuent. Depuis la racine du projet, exécuter les commandes avec FFmpeg disponible.

```powershell
ffmpeg -i "./supercircuits.webm" -t 150 -an -c:v libx264 -preset fast -crf 20 -movflags +faststart "./data/raw/videos/supercircuits-usa-150s.mp4"
ffmpeg -i "./PNNLParkingLot2.avi" -an -c:v libx264 -preset fast -crf 20 -movflags +faststart "./data/raw/videos/pnnl-parking-lot-2.mp4"
```

Le dépôt Commons affiche un marquage PD-automated pour le fichier Supercircuits. UCF distribue Parking Lot 2 et attribue le corpus au Pacific Northwest National Laboratory. Les vidéos restent des fichiers locaux dans `data/raw/videos/`. Le plan reçoit les images annotées avec les états correspondants sur le réseau local.

## Compléter l’étude

- **VIRAT Ground 2.0** est la piste pour obtenir plusieurs séquences longues de parkings extérieurs américains. Les scènes `VIRAT_S_0000` et `VIRAT_S_0002` sont des points de départ. Le corpus annote des activités et des trajectoires. Il faut relever les polygones et les états des places pour mesurer la classification. Kitware demande la signature d’un accord aux personnes qui accèdent à VIRAT Ground. [Corpus VIRAT](https://viratdata.org/) · [Inventaire visuel des scènes](https://ddd.uab.cat/pub/tfg/2024/tfg_8956241/NoraMendozaKareaga_TFG.pdf#page=14) · [Accord](https://viratdata.org/resources/VIRAT-Video-Data-Set-Protection-Agreement-1-4-11.pdf)
- **Woburn Mall** fournit un exemple géolocalisé de 60 s à 24 i/s dans un article de segmentation. L’auteur du clip le décrit comme un accéléré. Il est donc écarté de l’étude temporelle. [Article](https://arxiv.org/abs/1805.10485) · [Vidéo originale](https://www.youtube.com/watch?v=yojapmOkIfg)
- Une orthophoto est utile pour relever les rangées et les voies sur un site identifié. Les pixels à classifier doivent ensuite être repérés dans l’image de la caméra, et les dimensions utiles au guidage doivent être vérifiées. [Orthophotos USGS](https://www.usgs.gov/tools/download-data-maps-national-map)

Les deux scènes intégrées permettent de tester le flux d’inférence. Pour comparer des performances entre sites, annoter les entrées et sorties de places sur des séquences indépendantes, couvrir les conditions de lumière et relever séparément les faux libres, les états inconnus et le délai de confirmation.
