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

## Migration

Aucune action n'est requise : les récepteurs qui ne vérifient que la v1 continuent de
fonctionner. Migrez à votre rythme vers la v2 ; la v1 reste émise.
