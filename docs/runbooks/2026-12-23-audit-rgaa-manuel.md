# Runbook : audit RGAA manuel et mise à jour de la déclaration d'accessibilité

> REV-466 (tâche D01 du plan post-nuit). **Action du propriétaire** : un agent ne peut ni
> manipuler un lecteur d'écran ni un appareil réel, et ne doit jamais inventer un taux.
> Ce runbook dit quoi faire faire, et comment le reporter dans le code sans incohérence.

## État au 2026-12-23

- Seul axe-core est joué (`shell/e2e/a11y-audit.spec.ts`, ~30 pages). Aucun critère RGAA n'est
  vérifié à la main.
- `shell/src/pages/accessibility/status.ts` : `CONFORMITY_RATE = null`, donc la page
  `/accessibilite` affiche « non conforme » (règle RGAA : pas d'audit = non conforme).
- `shell/src/pages/accessibility/declaration.ts` : `auditDate`, `auditor`, `contactUrl` à `null`,
  `environment` = `["Automated", "NoManual"]`.

## 1. Faire réaliser l'audit

1. Référentiel : **RGAA 4.1.2** (106 critères), méthode technique de la DINUM.
2. Auditeur : interne formé ou prestataire ; il doit être nommé dans la déclaration.
3. Échantillon : l'auditeur le fixe (pages types + parcours complets). Point de départ, les
   pages déjà couvertes par axe (`DECLARATION.sample`). Parcours à inclure au minimum :
   connexion, catalogue → fiche d'item, carte (navigation clavier dans la carte et le panneau
   de couches), création d'une app dans le builder, formulaire de collecte `/collect/:token`,
   page publique `/public`, déclaration `/accessibilite`.
4. Environnements (base de référence RGAA) à exercer réellement, au moins :
   - NVDA (dernière version) + Firefox, Windows ;
   - JAWS + Firefox ou Chrome, Windows ;
   - VoiceOver + Safari, macOS et iOS ;
   - TalkBack + Chrome, Android (pour `/collect` et `/public`, usages terrain).
5. Taux : critères conformes / (conformes + non conformes), les non applicables exclus ; un
   critère est conforme s'il l'est sur **toutes** les pages de l'échantillon.

## 2. Reporter les résultats (un commit `docs(shell): …` ou `fix(shell): …`)

Dans `shell/src/pages/accessibility/status.ts` :

- `CONFORMITY_RATE` = le taux, nombre (ex. `72.5`).

Dans `shell/src/pages/accessibility/declaration.ts` :

- `auditDate` = date de fin d'audit, `AAAA-MM-JJ` ;
- `auditor` = nom de l'auditeur ou du prestataire ;
- `nonConformities` = une chaîne par non-conformité (« Critère 7.1 : … ») ;
- `derogations` = dérogations pour charge disproportionnée, chacune justifiée ;
- `environment` = retirer `"NoManual"`, ajouter chaque combinaison exercée en clair
  (ex. `"NVDA 2024.4 + Firefox 128 (Windows 11)"`) ; `"Automated"` peut rester ;
- `tools` = ajouter les outils manuels (Colour Contrast Analyser, Web Developer, etc.) ;
- `sample` = l'échantillon réellement audité. **Attention** : le test
  `declaration.sample.test.ts` exige que chaque page annoncée soit jouée par
  `e2e/a11y-audit.spec.ts`. Une page ajoutée à l'échantillon s'ajoute aussi à cette spec.
- `contactUrl` = URL ou `mailto:` du contact d'accessibilité de l'instance de référence.

Portes de cohérence (vitest, `shell/src/pages/accessibility/declaration.test.ts`) :

- un taux sans date ISO, sans auditeur, avec `"NoManual"` ou sans environnement manuel → rouge ;
- pas de taux mais un auditeur, des non-conformités ou sans `"NoManual"` → rouge.

Vérification : `cd shell && npx vitest run src/pages/accessibility src/pages/AccessibilityStatementPage`,
puis ouvrir `/accessibilite` et relire le statut (« partiellement conforme » de 50 à 99,99 %).

## 3. Après l'audit

- Fermer REV-466 dans `docs/revue/2026-09-04-backlog.md` avec la date et le commit.
- Publier un schéma pluriannuel et un plan d'action annuel si l'exploitant y est soumis
  (hors dépôt : propre à chaque exploitant).
- Limite connue : la déclaration est unique dans le bundle, pas paramétrable par instance
  (aucune variable d'environnement). Un exploitant tiers qui publie sa propre déclaration doit
  forker ces deux fichiers ; à rouvrir si le besoin se présente.
- Le lien vers `/accessibilite` manque encore sur `/sites`, `/embed` et `/collect` (REV-467 d).
