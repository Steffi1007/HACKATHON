# Architecture locale

React et MapLibre affichent la carte. Le plan tactile SVG exploite un référentiel local distinct des coordonnées GPS et des pixels de caméra. Le profil de véhicule versionné est enregistré dans le navigateur. Les dimensions transmises à l’API sont en millimètres.

FastAPI sert le build Vite et l’API sous `/api/v1`. La migration initiale SQLite crée les tables de parkings, places, véhicules, lectures, événements d’occupation vidéo et état de lecture. Les étages, entrées et graphes orientés sont des configurations versionnées intégrées au plan. Les zones vidéo ont des identifiants de place et versions indépendants.

Le worker OpenCV/PyTorch détient un verrou local exclusif. Les contrôles écrivent une commande numérotée. Le worker ne peut publier un traitement terminé que si ce numéro est toujours courant. Une transaction SQLite publie révision, horloge média, états et aperçu. Une nouvelle boucle, un redémarrage, un changement de source ou un saut ouvre un nouveau run et réinitialise la stabilisation. La boucle reste visible dans le diagnostic.

| Interface | Fonction |
|---|---|
| `GET /api/v1/health` | Disponibilité API, présence du modèle et configuration de carte |
| `GET /api/v1/parkings`, `/{id}`, `/{id}/plan`, `/{id}/states` | Liste, recherche, fiche, plan et snapshot d’états |
| `GET /api/v1/parkings/{id}/states?camera=true` | États et dernière image annotée de la même révision pour le plan du parking |
| `GET /api/v1/vehicles/makes`, `/models`, `/variants` | Catalogue et variantes |
| `POST /api/v1/compatibility`, `/recommendations`, `/routes/confirm` | Contraintes, candidats et confirmation revalidée |
| `GET /api/v1/events` | Signal SSE révisionné, reprise par snapshot HTTP |
| `GET /api/v1/demo/sources`, `/preview` et `POST /api/v1/demo/playback` | Diagnostic et commandes locales |

Le routage utilise NetworkX et le plus court chemin pondéré. La marge de prototype est de 500 mm en longueur, 350 mm en largeur et 100 mm en hauteur. Les limites connues sont appliquées à l’entrée, au trajet et à la place. Un état incertain ou une contrainte non confirmée exclut la place de la recommandation. Les données récentes de lecture expirent après 5 s sans image traitée. Une pause est affichée comme telle.

L’API expose ses requêtes dans [Swagger UI](http://127.0.0.1:8000/docs). Les événements SSE portent une révision, une identité de run et une fraîcheur. Le navigateur reprend avec un snapshot à la reconnexion, puis conserve la sélection tant que son état le permet.
