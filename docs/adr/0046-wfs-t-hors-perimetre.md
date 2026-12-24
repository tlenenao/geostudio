# ADR 0046 : WFS transactionnel (WFS-T) hors périmètre

- Statut : acceptée (décision de Tanguy, 2026-12-23)
- Date : 2026-12-23
- Source : plan post-nuit 2026-12-22, tâche I05 ; ADR 0004, 0018, 0032

## Contexte

Le cœur sert WFS 2.0 en lecture (ADR 0018) et l'écriture des données par OGC API Features Part 4
(ADR 0004). Des clients bureautiques (QGIS, ArcGIS Pro) savent éditer par WFS-T. Les ADR 0018 et
0032 notaient déjà « pas de WFS-T » comme frontière, sans décision dédiée.

## Décision

1. **WFS-T n'est pas implémenté** (ni `Transaction`, ni `LockFeature`, ni `GetFeatureWithLock`).
   `/v1/ows/wfs` reste en lecture seule : la capacité déclare `ImplementsTransactionalWFS` = `FALSE`,
   une requête `Transaction` reçoit `OperationNotSupported` (400).
2. **Une seule voie d'écriture** : OGC API Features Part 4 (`create-replace-delete`, annoncée dans
   `/conformance`). Elle porte déjà `can()`, RLS, `If-Match`, audit et limites géographiques ; une
   seconde voie (XML, verrous WFS, identifiants GML) doublerait ces gardes, contraire à la leçon des
   jumelles oubliées (piège 14).
3. **Rien n'est annoncé** : aucune classe ou contrainte transactionnelle WFS dans `/conformance`, ni
   dans la capacité. La description OpenAPI de `GET /v1/conformance` renvoie à cette ADR.

## Conséquences

- L'édition depuis un client bureautique passe par OGC API Features Part 4 quand le client la
  supporte (fournisseur « OGC API - Features » de QGIS selon sa version, non vérifié ici), sinon
  par le shell ou l'API REST. Un client qui ne parle que WFS-T ne peut pas éditer.
- Rouvrir la question exige une ADR qui remplace celle-ci, avec une ETS WFS 2.0 transactionnelle
  jouée en CI (règle d'annonce de l'ADR 0032).
