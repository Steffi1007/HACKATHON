# Démonstration en deux minutes

Avec `./scripts/start.ps1 -Demo`, la relecture expérimentale démarre automatiquement. Sur l’accueil, suivre l’heure simulée et ouvrir Bercy Village ou Les Jardins de Bercy. Dans **Démo**, choisir une source à observer pour comparer son image annotée et l’état du plan. Sur la source A, suivre A05 vers 09:00:17. Sur la source B, suivre B07 entre 09:00:06 et 09:00:10 du premier passage.

1. Pour le parcours déterministe, démarrer avec `./scripts/start.ps1 -Mode scenario -Demo`, ou choisir **Mode scénario** dans **Démo**. Depuis **Mon véhicule**, choisir Peugeot, 208, la génération 2023 et la variante disponible. Enregistrer.
2. Sur la carte, sélectionner **Bercy Village**, ouvrir sa fiche et garder **Entrée Sud**. Ouvrir le plan.
3. Sélectionner la recommandation **A01** et choisir cette place. Le trajet de 27 m est calculé sur le plan schématique. Observer les instructions et le tracé.
4. Ouvrir **Démo** dans un second onglet sur le même serveur. Cliquer sur **Place A01 occupée**. Revenir au premier onglet. Le guidage est interrompu et propose une alternative à confirmer.
5. Dans **Démo**, cliquer sur **A · Vue aérienne**. L’image annotée et les états des places avancent ensemble. Mettre en pause, puis choisir **B · Vue oblique**. Les deux sources sont des vidéos enregistrées. Les parkings de la carte restent fictifs.

Pour le parcours à deux niveaux, revenir en mode scénario et ouvrir **Quai de Seine**. Le niveau −2 est accessible par la rampe du plan synthétique. Les filtres de localisation et les recherches utilisent les parkings fictifs de cette zone.

## Captures mobiles

- [Accueil avec carte en ligne](captures/01-accueil-en-ligne.png) · [Fond de secours](captures/01-accueil.png)
- [Fiche du parking](captures/02-parking.png)
- [Plan et guidage](captures/03-plan.png)
- [Profil véhicule](captures/04-vehicule.png)
- [Alternative après un changement d’état](captures/05-alternative.png)
- [Diagnostic vidéo](captures/06-diagnostic.png)
