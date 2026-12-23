# Vérifier la signature des webhooks sortants

GeoStudio signe chaque appel sortant (webhooks de l'outbox, canaux webhook des alertes et des
rapports planifiés) avec le secret du coffre de type `bearer_token` désigné par la destination.
Deux signatures sont envoyées **en parallèle** : la v1 historique et la v2 horodatée.

| En-tête | Contenu |
| --- | --- |
| `X-GeoStudio-Signature` | v1 : `sha256=` + HMAC-SHA256 hexadécimal du **corps seul** (inchangée) |
| `X-GeoStudio-Timestamp` | v2 : secondes Unix de l'envoi (recalculé à chaque tentative de livraison) |
| `X-GeoStudio-Signature-V2` | v2 : `v2=` + HMAC-SHA256 hexadécimal de `"<timestamp>.<corps>"` |

Le corps est du JSON compact à clés triées ; vérifiez toujours les **octets reçus**, sans les
re-sérialiser. Les webhooks de l'outbox portent en plus `X-GeoStudio-Event` et
`X-GeoStudio-Delivery` (identifiant stable entre les tentatives : utilisez-le pour dédoublonner).

## Pourquoi la v2

La v1 ne couvre que le corps : un appel capturé peut être rejoué indéfiniment avec une signature
valide. La v2 lie la signature à l'horodatage ; le récepteur refuse ce qui est trop ancien.

## Vérification côté récepteur

1. Lire `X-GeoStudio-Timestamp` ; refuser si la différence avec l'horloge locale dépasse la
   **fenêtre de tolérance recommandée : 5 minutes** (dans les deux sens, pour absorber la dérive
   d'horloge).
2. Calculer `HMAC_SHA256(secret, timestamp + "." + corps_brut)` en hexadécimal, préfixé de `v2=`.
3. Comparer à `X-GeoStudio-Signature-V2` en **temps constant**.

```python
import hashlib, hmac, time

def verify(secret: str, body: bytes, headers: dict, tolerance_s: int = 300) -> bool:
    ts = headers["X-GeoStudio-Timestamp"]
    if abs(time.time() - int(ts)) > tolerance_s:
        return False
    expected = "v2=" + hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, headers["X-GeoStudio-Signature-V2"])
```

Les nouvelles livraisons après un échec sont re-signées avec un horodatage frais : une fenêtre de
5 minutes n'empêche donc pas les retries (jusqu'à 24 h). Pour une protection complète contre le
rejeu dans la fenêtre, mémorisez `X-GeoStudio-Delivery` (outbox) ou le couple
horodatage+signature.

## Rotation du secret

`POST /v1/webhooks/{id}/rotate-secret` (`{"secretName": "<nouveau bearer_token>", "graceHours": 24}`,
privilège `automation.manage`, audité `webhook.rotate_secret`) ou la page **Paramètres → Webhooks
sortants**. Le nouveau secret signe aussitôt `X-GeoStudio-Signature` et `X-GeoStudio-Signature-V2` ;
pendant `graceHours` (0 à 168, 24 par défaut) l'ancien secret signe en plus, avec le **même
horodatage** :

| En-tête | Contenu |
| --- | --- |
| `X-GeoStudio-Signature-Previous` | v1 calculée avec l'ancien secret |
| `X-GeoStudio-Signature-V2-Previous` | v2 calculée avec l'ancien secret |

Procédure sans coupure : (1) faire accepter au récepteur l'une **ou** l'autre signature v2
(`-V2` puis `-V2-Previous`), (2) tourner le secret, (3) installer le nouveau secret côté récepteur
avant la fin de la grâce. `graceHours: 0` coupe l'ancien secret immédiatement (fuite suspectée).
Un ancien secret supprimé ou illisible est ignoré : la livraison part signée par le nouveau seul.

## Journal des livraisons et rejeu

`GET /v1/webhooks/{id}/deliveries?status=pending|delivered|failed|forbidden&limit=100` liste les
livraisons (les plus récentes d'abord, 500 au plus, conservées 30 jours) avec le corps envoyé,
le nombre d'essais et la dernière erreur. `POST /v1/webhooks/{id}/deliveries/{deliveryId}/replay`
remet une livraison en file (destination active exigée : réactivez-la d'abord par
`PATCH {"enabled": true}`) ; elle repart avec le même `X-GeoStudio-Delivery` et un horodatage frais.
La page **Webhooks sortants** offre le journal filtrable, le rejeu et la rotation.

## Événements

Le corps JSON porte toujours `event`, `tenantId`, `occurredAt`, puis des identifiants seuls
(jamais de valeur de champ : les champs sensibles ne sortent jamais). Un événement portant un
identifiant d'objet n'est délivré qu'à un webhook dont le créateur peut lire cet objet au moment
de l'émission, revérifié à la livraison (sinon : statut `forbidden`, sans nouvel essai) ; un
créateur limité géographiquement sur une collection ne reçoit pas son `feature.changed`.

| Événement | Champs | Émis quand |
|---|---|---|
| `item.created` | `itemId`, `resourceType` | création d'un item |
| `item.updated` | `itemId`, `resourceType` | modification d'un item |
| `item.deleted` | `itemId` | suppression d'un item |
| `item.published` | `itemId`, `resourceType` | passage de non publié à publié (pas de répétition) |
| `feature.changed` | `collectionId`, `fid`, `op` (`create`/`update`/`restore`/`delete`, ou `bulk` : voir plus bas) | écriture d'une entité : API OGC Features, formulaire, soumission approuvée, cascade de relation |
| `alert.fired` | `itemId` | une règle d'alerte passe à `firing` (sans la valeur mesurée) |
| `pipeline.run.finished` | voir ADR 0027 | fin d'un run de pipeline |
| `submission.pending` | voir ADR 0027 | soumission publique en attente |

Écritures en masse (import en ajout, `writer.collection`) : un seul `feature.changed` agrégé par
import ou par run (un événement par ligne saturerait l'outbox), avec `fid: null`, `op: "bulk"`,
`source` (`import`/`pipeline`), les compteurs `inserted`/`updated`/`deleted` et `runId` (run de
pipeline, sinon `null`). Rien n'est émis si aucune ligne n'a changé. Relisez la collection pour
connaître les entités concernées.

## Migration

Aucune action n'est requise : les récepteurs qui ne vérifient que la v1 continuent de
fonctionner. Migrez à votre rythme vers la v2 ; la v1 reste émise.
