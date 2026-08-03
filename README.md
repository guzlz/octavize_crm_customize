# Boat Accessories Customizations

Module Odoo 19 (Community) réécrivant le flux standard Vente → Facture
→ Fabrication → Livraison, pour imposer l'ordre inverse de celui
d'Odoo : devis confirmé → facture brouillon auto-créée → validation
manuelle de la facture → déclenchement de la fabrication ET de la
livraison seulement à la comptabilisation.

## Pourquoi ce module

Dans le flux Odoo standard, la fabrication démarre dès la confirmation
du devis — un risque financier pour un atelier qui fabrique des
accessoires sur mesure (bateau) sans garantie de paiement préalable.
Ce module inverse la logique : rien n'est engagé en fabrication ni en
livraison tant que la facture n'a pas été validée et comptabilisée,
ce qui sécurise la trésorerie en évitant de produire pour un client qui
n'a pas encore réglé. Le module calcule aussi automatiquement les
délais de fabrication (5 semaines) à partir de la date de livraison
souhaitée, pour un planning de production réaliste sans calcul manuel.

Cas d'usage : tout atelier ou fabricant sur commande qui veut
sécuriser son cycle vente → paiement → production plutôt que produire
avant encaissement.

## Aperçu

_Captures d'écran à venir._

## Ce que fait le module

`sale.order._action_confirm()` est surchargé pour ne lancer aucun
approvisionnement à la confirmation, et créer automatiquement une
facture en brouillon. `account.move._post()` valide qu'une date de
livraison est fixée au moins 5 semaines dans le futur (délai métier
fabrication), puis, une fois la facture comptabilisée, déclenche le
véritable approvisionnement (fabrication + livraison) pour chaque
commande liée. `mrp.production` récupère automatiquement sa date de
début (5 semaines avant échéance) et rattache le produit fabriqué à la
livraison existante de la commande (ou en crée une). Quatre wizards
permettent la modification en masse de nomenclatures (composants,
opérations, opérations de consommation), avec un wizard généralisé
(`change.bom.batch`) qui semble recouvrir les trois autres, plus
ciblés.

## Impact sur l'instance

Ce module change fondamentalement le déclenchement de la fabrication
et de la livraison sur toute commande de vente : plus rien ne se lance
à la confirmation du devis, tout attend la comptabilisation de la
facture. Inadapté tel quel à une instance où le flux « facturation
avant travaux » n'est pas voulu.

## Plateforme et prérequis d'installation

- Odoo 19.0, dépend de [`octavize_crm_boat`](https://github.com/guzlz/octavize_crm_boat)
  (repo séparé — ce module étend son propre `sale.order`), `sale_mrp`,
  `sale_stock`.
- **Le délai de fabrication de 5 semaines minimum est codé en dur** à
  trois endroits distincts (`account_move.py`, `mrp_production.py`,
  `sale_order.py`), non configurable depuis l'UI.

## Limites connues

- `views/sale_order_views.xml` existe comme fichier mais est commenté
  dans le manifest, donc non chargé — état intermédiaire à vérifier
  avant toute réutilisation.
- Le délai de 5 semaines nécessite une modification de code à 3
  endroits pour être changé (pas de paramètre centralisé).
- Les méthodes internes de rattachement facture/livraison avalent les
  exceptions et se contentent de logger + poster un message au
  chatter : un échec silencieux peut passer inaperçu en production.
- `account_payment_register.py` est un fichier quasi vide conservé
  pour traçabilité d'un refactoring antérieur (la logique de paiement
  a été déplacée sur `account.move._post()`).
- 4 wizards BOM avec chevauchement fonctionnel apparent, sans
  dépréciation explicite des plus anciens dans le code.
- Pas de test automatisé.

## Réutilisation

Fortement couplé au métier bateau (délai fixe, dépendance à
`octavize_crm_boat`) — le pattern de réordonnancement du flux
Vente→Facture→Fabrication est transposable à d'autres secteurs, mais
le code lui-même nécessite adaptation avant réutilisation hors de ce
contexte.

## Licence

LGPL-3 — voir [LICENSE](LICENSE).
