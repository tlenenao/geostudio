# 0046 — Analyse antivirus des fichiers téléversés : ClamAV en service optionnel

Statut: acceptée
Source : REV-451 (ASVS V5.4.3) ; décision de Tanguy du 2026-12-22 (S13 : « ClamAV en profil Docker
optionnel, éteint par défaut ») ; précédents ADR 0018/0020/0025 (pas de dépendance GPL embarquée).

## Contexte

Les pièces jointes de collection et les fichiers des soumissions publiques (anonymes) sont servis tels
quels aux autres utilisateurs. Le reniflage de contenu (`app/upload_sniff.py`) refuse les exécutables
déguisés et les types actifs, mais aucun fichier n'est analysé contre des signatures de malveillance.

## Décision

- **clamd (ClamAV, GPL-2.0)** en service séparé, profil compose `antivirus`, **éteint par défaut**.
  Le cœur l'interroge par le protocole réseau `INSTREAM` (client stdlib `app/antivirus.py`) : rien
  n'est lié ni embarqué, l'image amont `clamav/clamav-debian` (multi-arch, épinglée par digest) n'est
  ni reconstruite ni redistribuée par GeoStudio. Même statut qu'un service tiers joint par le réseau.
- Interrupteur unique `CORE_CLAMAV_ADDRESS` (hôte:port) ; vide = aucune analyse.
- Surfaces analysées : confirmation de pièce jointe (`POST …/attachments`, objet S3 lu en flux) et
  soumission publique (`POST /public/submit/{token}`, fichier en mémoire, borné à 25 Mo).
- Positif : objet supprimé (pas de préfixe de quarantaine : rien d'infecté ne reste servi ni
  sauvegardé), réponse 422 `malware_detected`, audit `attachment.malware_detected` (signature, clé)
  pour une pièce jointe, journal applicatif pour une soumission anonyme.
- **Fermé par défaut** : clamd posé mais injoignable, en erreur ou au-delà de `StreamMaxLength`
  = 503 `antivirus_unavailable`, jamais d'acceptation sans analyse ; l'objet est gardé pour un rejeu.

## Conséquences

- Hors périmètre : imports de données (`/uploads`, rasters, tuiles 3D, terrain) — le contenu est
  transformé et jamais redistribué tel quel ; vignettes et icônes, limitées à des images reniflées.
- Coût : ~1,2 Go de RAM pour clamd (signatures chargées) et ~300 Mo de signatures téléchargées par
  freshclam (accès sortant à `database.clamav.net`), d'où le profil optionnel.
- Helm : `CORE_CLAMAV_ADDRESS` exposé dans les valeurs, sans sous-chart clamd (l'opérateur fournit
  le service).
