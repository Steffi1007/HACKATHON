# Origine des données

## Corpus annotés

- **PKLot** · VRI / UFPR, Almeida et al., *Expert Systems with Applications*, 2015. CC BY 4.0. L’archive officielle de 4 898 276 304 octets contient les images, les XML et les vignettes de places labellisées. ParkAI emploie les vignettes de `PKLotSegmented`, dont le chemin conserve caméra, météo, jour, image, identifiant de place et classe. SHA-256 `e89bbc1dc735298c478688d50c7a682fb3b0076a87b6634923132709f2d2fa9b`. [Source officielle](https://web.inf.ufpr.br/vri/databases/parking-lot-database/)
- **CNR-EXT** · Amato et al., *Expert Systems with Applications*, 2017. ODbL 1.0. Export officiel des vignettes de neuf caméras et labels `LABELS/all.txt`. SHA-256 `84169527af6ad6aaf51729663b59283bc5f28368ff9ddd7856198eec226056d6`. [Projet CNRPark+EXT](https://cnrpark.it/?source=post_page---------------------------)
- **Véhicules** · `vehicle-makes-models` v1.0.3, `vehicle-data-csv.zip`, ODbL. La source contient 31 520 lignes et le catalogue de démo en retient 14. Les gabarits ont été vérifiés contre l’export et filtrés par plages plausibles. Les fiches de constructeurs et l’inclusion des rétroviseurs restent à vérifier avant un usage réel. [Release v1.0.3](https://github.com/gor3a/vehicle-makes-models/releases/tag/v1.0.3), [audit local](vehicle-audit.json)

## Vidéos et cartes

- **Scène A** · vidéo et masque de l’archive utilisateur. Les limites des rectangles issus du masque ont été resserrées pour les 16 places retenues, avec l’identifiant d’origine conservé. [Vidéo A](https://github.com/naveeen0308/Parking-space-detector-and-counter/blob/main/parking_1920_1080.mp4), [masque A](https://github.com/computervisioneng/parking-space-counter/blob/master/mask_1920_1080.png)
- **Scène B** · 16 quadrilatères redessinés en écartant les rectangles couvrant l’allée et les chevauchements. [Vidéo B](https://github.com/sanjarbek1030/ParkingSpaceDetector/blob/main/parking_cctv.mp4), [zones d’origine](https://github.com/sanjarbek1030/ParkingSpaceDetector/blob/main/parking_spots.json)
- **Scènes mobiles complémentaires** · décodées pour le contrôle du ZIP, hors inférence en raison de la stabilisation à réaliser. [Fichiers d’origine](https://github.com/mirdulaabalaji/Smart-Parking-System), [diagnostic de décodage](video-decode.json)
- **Carte extérieure** · fond OpenFreeMap Dark avec attribution OpenStreetMap et OpenMapTiles fournie par le style. Le fond de secours est un schéma local. Les coordonnées des parkings, les noms de démonstration, les plans et les limites physiques sont synthétiques. [OpenFreeMap](https://openfreemap.org/quick_start/)
