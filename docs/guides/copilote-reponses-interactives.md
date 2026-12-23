# Réponses interactives du copilote

Le copilote peut répondre à une question par une **carte interactive** affichée dans le chat :
indicateurs, graphique, tableau, filtres. La carte est rendue par le même moteur que les
applications, avec vos droits : elle ne montre que les données que vous pouvez déjà lire.
Elle n'est **pas enregistrée** tant que vous ne le demandez pas. Décision :
[ADR 0043](../adr/0043-ui-generative-ephemere.md).

## Où l'utiliser

- **Dans une application publiée** : bouton « Poser une question » de l'en-tête. Le copilote
  est en lecture seule ; seule l'action « Enregistrer » d'une carte peut créer quelque chose.
- **Dans le builder d'application** : panneau « Copilote ». La carte peut être insérée dans
  l'application en cours d'édition.

Les autres assistants (SQL Lab, requête visuelle, éditeur de carte, expressions…) ne produisent
pas de carte. Si le bouton n'apparaît pas, le copilote n'est pas activé sur l'instance : voyez
votre administrateur.

## Ce que contient une carte

Une carte est un petit tableau de bord d'une seule page. Le copilote la compose, le cœur la
vérifie, puis le navigateur la revérifie avant de l'afficher. Limites :

- au plus **12** widgets, conteneurs et widgets imbriqués compris ;
- au plus **4** sources de données, chacune une collection ou un jeu de données que vous
  pouvez lire ; aucune adresse externe ;
- au plus **8** variables ;
- au plus **32 000** caractères de description.

Widgets possibles : `addressSearch`, `basemapGallery`, `chart`, `datasetCard`,
`dateRangeFilter`, `directions`, `drawer`, `featureReport`, `filter`, `gallery`, `image`,
`indicator`, `list`, `modal`, `nav`, `pivot`, `richSection`, `selectFilter`, `sliderFilter`,
`table`, `tabs`, `text`, `timePlayer`, `variableInput`.

Jamais dans une carte : `form`, `analysis`, `button` et `hero` (ils écrivent, lancent un
traitement ou naviguent), `map` (crée un élément carte) et `swipe` (lit des couches hors des
sources contrôlées). Une carte ne peut donc rien modifier par elle-même.

Les **composants tiers** (extensions) n'apparaissent que si un administrateur les a déclarés
utilisables par le copilote. Un composant qui contacte un site externe ou déclare un effet
s'affiche d'abord comme un emplacement : il n'est chargé qu'après votre clic sur « Confirmer ».

## Garder le résultat

| Où | Bouton | Effet |
| --- | --- | --- |
| Builder | « Importer » | Ajoute les widgets de la carte sous ceux de la page active, en une seule étape annulable. Rien n'est écrit avant votre enregistrement habituel de l'application. |
| Application publiée | « Enregistrer » | Propose de créer un tableau de bord (titre = votre question). Une fenêtre récapitule l'action ; après « Confirmer », le tableau de bord est créé et ouvert dans le builder. |

L'insertion est refusée (« Proposition ignorée ») si un widget de la carte porte le même
identifiant qu'un widget existant, ou si une source ou variable de même nom diffère.

## Ce qui n'est pas gardé

La carte vit seulement dans le chat ouvert : elle est remplacée par la réponse suivante et
disparaît à la fermeture du panneau. Elle n'entre pas dans l'historique du chat ; pour la
revoir, reposez la question. Le cœur ne garde qu'une empreinte de la carte dans le journal
d'audit.

## Quand ça ne marche pas

- **« Proposition ignorée (invalide) : renderEphemeralUi »** : le navigateur a refusé la
  carte reçue (type de widget inattendu). Reformulez la question.
- **Un widget affiche une erreur** : la source n'est plus lisible (droits retirés, collection
  supprimée). La carte ne contourne jamais un refus d'accès.
- **Pas de carte, seulement du texte** : le copilote n'a pas produit de carte valide en six
  essais, ou la question n'en appelait pas. Demandez explicitement « montre-moi… sous forme de
  tableau de bord ».
