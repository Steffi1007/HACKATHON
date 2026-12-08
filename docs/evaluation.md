# Évaluation de l’occupation

Le modèle utilise les descripteurs de MobileNetV3 Small préentraîné sur ImageNet. L’entraînement sur CPU a adapté une tête binaire aux vignettes PKLot. Les seuils de production sont 0,20 pour libre et 0,80 pour occupée. Entre les deux, l’état reste inconnu. Le worker exige trois observations consécutives du même état à 2 Hz de temps média et bascule immédiatement en inconnu en cas d’observation contradictoire.

## Résultats

| Évaluation | Observations de vérité terrain évaluables | F1 macro | Prédictions inconnues | Faux libres |
|---|---:|---:|---:|---:|
| PKLot, validation UFPR | 1 006 | 0,985 | 1,19 % | 1 / 491 |
| PKLot, test PUCPR | 1 300 | 0,991 | 1,69 % | 0 / 636 |
| CNR-EXT, test externe | 2 160 | 0,937 | 5,37 % | 63 / 1 092 |
| A, vidéo avec stabilisation | 129 | 0,894 | 18,60 % | 0 / 24 |
| B, vidéo avec stabilisation | 155 | 0,780 | 21,94 % | 0 / 12 |

Un faux libre est une prédiction **libre** alors que la référence est **occupée**. Le dénominateur est le nombre de prédictions libres avec une vérité terrain lisible. Les prédictions inconnues sur une classe lisible réduisent son rappel. Les 28 annotations ambiguës sur A et les 6 sur B sont comptées à part. La cible image de 0,90 est atteinte sur le site PUCPR. Les deux clips ont 0 faux libre observé sur de petits effectifs, tandis que CNR-EXT révèle 5,77 % de faux libres sur un corpus externe plus large. Les intervalles proches dans le même clip ne sont pas indépendants.

Le F1 macro vidéo par image avant stabilisation est de 0,950 sur A et 1,000 sur B pour les annotations évaluables. Sur B, le lissage prolonge l’état inconnu lors de certains changements et explique une partie de l’écart.

| Mesure | A | B |
|---|---:|---:|
| Images analysées à 2 Hz | 57 | 29 |
| Zones par image | 16 | 16 |
| Temps d’inférence médian | 28,50 ms | 32,22 ms |
| Temps d’inférence p95 | 32,02 ms | 44,72 ms |
| Décodage, inférence et préparation d’aperçu p95 | 43,70 ms | 74,95 ms |
| Délai de confirmation observé sur les changements annotés | 0 à 2 s de média | 1 à 3,5 s de média |

Le délai de confirmation est mesuré depuis la première image annotée comme claire autour du changement. Le pas d’annotation limite sa résolution. Les deux changements mesurés sur A sont dans la cible indicative de 3 s. Deux libérations sur B prennent 3,5 s.

Sur l’API locale, le p95 de 25 requêtes de recommandation est de 27,3 ms. Sur 12 mises à jour vidéo A, le p95 entre la publication du worker et la réception du signal SSE est de 254 ms. Il est de 271 ms jusqu’à la réception du snapshot HTTP correspondant. [Mesures runtime](runtime-metrics.json)

## Protocole et fichiers

- PKLot compte 5 600 vignettes d’entraînement, 1 006 de validation et 1 300 de test. L’entraînement et la validation UFPR sont séparés par date d’acquisition, les deux classes sont équilibrées au sein de chaque caméra et les doublons binaires sont éliminés. Toutes les images PUCPR du sous-ensemble sont réservées au test.
- CNR-EXT fournit un test externe de 2 160 vignettes réparties sur neuf caméras. Les deux clips sont restés hors entraînement et hors choix des seuils. Les labels ont été annotés visuellement sur des bandes temporelles et sur les vues larges.
- [Métriques des corpus d’images et des caméras](metrics-images.json) · [Métriques vidéo et transitions](metrics-video.json) · [Annotations vidéo](../configs/video-labels.json) · [Vue A annotée](zones-A.jpg) · [Vue B annotée](zones-B.jpg)
