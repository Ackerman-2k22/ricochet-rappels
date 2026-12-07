# Journal des décisions

Une entrée par décision, datée, la plus récente en haut. Une décision qui change est corrigée par une
nouvelle entrée, jamais effacée.

## 2026-12-07 — Faisabilité : on continue sur les rappels alimentaires

- **Décision** : seuil de faisabilité atteint, le sujet est conservé. Le plan B (qualité de l'eau, PFAS) est abandonné.
- **Mesure officielle** : workflow `faisabilite.yml`, [exécution 47785430898](https://github.com/Ackerman-2k22/ricochet-rappels/actions/runs/47785430898),
  le 07/12/2026 à 09:00 UTC, sur les exports RappelConso V2 et Open Food Facts téléchargés à l'exécution.
  - 14 216 fiches alimentaires ; 4 883 avec une estampille FR lue ; 9 178 avec un code-barres valide.
  - **3 388 rappels reliés** à un produit d'une autre marque de la même usine (seuil : 200) :
    3 177 par l'estampille, 1 099 par le GTIN. Pour 3 363 d'entre eux, le produit existait déjà dans Open Food Facts le jour du rappel.
  - 1 023 extensions à 1-30 jours (cible du modèle) ; 1 663 usines servant au moins deux marques.
- **Règle de comptage adoptée** (proposée le 20/11/2026) : un rappel sans marque connue (2 020 fiches) ne compte
  pas dans le verdict ; il est compté à part (460 reliés). Le verdict ne dépend pas de cette règle.
- **Limite connue** : des marques mal orthographiées créent de fausses « autres marques ». Elles seront traitées
  par l'appariement flou (Splink) en couche silver ; le volume mesuré est très au-dessus du seuil.
- Retard sur le planning : la décision était prévue le 27/11/2026, elle est consignée le 07/12/2026.
