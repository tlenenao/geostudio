# Clauses de sous-traitance (art. 28 § 3 RGPD) — modèle

> **Modèle fourni par GeoStudio — À compléter par l'exploitant ; ne constitue pas un avis juridique.**

Clauses types à insérer dans le contrat entre le responsable de traitement (le client)
et le sous-traitant (l'exploitant de l'instance GeoStudio). Les engagements techniques
renvoient aux fonctions du logiciel.

1. **Objet** — mise à disposition d'une instance GeoStudio (catalogue, cartes, applications, pipelines). À compléter par l'exploitant.
2. **Durée** — À compléter par l'exploitant.
3. **Nature et finalité** — hébergement et traitement des données du client pour les seules finalités qu'il définit.
4. **Catégories de données et de personnes** — voir le [registre](registre-traitements.md). À compléter par l'exploitant.
5. **Instructions documentées** — le sous-traitant ne traite les données que sur instruction écrite du client.
6. **Confidentialité** — les personnes autorisées sont soumises à une obligation de confidentialité ; leurs accès passent par des rôles à privilèges et sont journalisés (`audit_log`).
7. **Sécurité (art. 32)** — mesures décrites dans l'[AIPD](aipd-modele.md) et le [dossier d'homologation](homologation-rgs.md).
8. **Sous-traitants ultérieurs** — uniquement ceux activés par configuration et listés dans la [carte des flux](flux-de-donnees.md) : fournisseur LLM du copilote, fournisseur d'embeddings, service de géocodage, fonds de carte, connecteurs de pipeline. Liste effective : À compléter par l'exploitant. Le client est informé de tout ajout et peut s'y opposer.
9. **Droits des personnes** — le sous-traitant assiste le client : export RGPD par utilisateur (`core/app/compliance/export.py`), anonymisation (`core/app/compliance/accounts.py`).
10. **Assistance AIPD et notification de violation** — le sous-traitant fournit le modèle d'AIPD et notifie toute violation dans un délai de : À compléter par l'exploitant.
11. **Fin du contrat** — suppression complète des données du tenant par `purge_tenant` (`core/app/compliance/purge.py`, base et stockage S3), avec reçu de purge, ou restitution préalable via l'export. Délai : À compléter par l'exploitant.
12. **Audits** — le sous-traitant met à disposition le journal d'audit scellé et permet les audits du client. Modalités : À compléter par l'exploitant.
