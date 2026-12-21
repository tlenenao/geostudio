# @geostudio/sdk

Types TypeScript du contrat DOM v1 des widgets d'extension GeoStudio.

**Statut du contrat : DOM v1 gelé depuis la 1.0-rc (ADR 0031)**, il n'évolue plus que par
ajouts. **Statut du paquet : non publié sur npm** (`"private": true`). Installation depuis le
dépôt : `npm pack` dans `sdk/`, puis `npm i -D ./geostudio-sdk-<version>.tgz`.

```ts
import type { GeoStudioWidgetElement } from "@geostudio/sdk";
```

Voir le guide SDK (`docs/guides/`) et l'ADR 0031. La version du paquet est celle de GeoStudio ;
le contrat v1 est additif.
