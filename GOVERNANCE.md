# Gouvernance / Governance

## Français

**Qui décide.** GeoStudio a un mainteneur, Tanguy Lenen (`@tlenenao`), qui décide des orientations,
fusionne et publie. Les décisions structurantes sont écrites : feuille de route
(`docs/vision/`), décisions d'architecture (`docs/adr/`).

**Comment le code est écrit.** L'essentiel du code est écrit par des agents IA (Claude) pilotés par le
mainteneur, sous des garde-fous publics : revue par tâche et revue finale, tests obligatoires, portes de
CI. Le processus est décrit dans [`docs/PROCESSUS.md`](docs/PROCESSUS.md).

**Contributions humaines.** Les PR sont bienvenues (D12). Chaque commit d'une PR externe doit porter un
`Signed-off-by:` (DCO, [developercertificate.org](https://developercertificate.org)) : `git commit -s`.
Les commits d'agents du flux interne `dev` → `main` (trailer `Co-Authored-By`) ne sont pas soumis à ce
contrôle : ils sont sous la responsabilité du mainteneur, qui les relit et les fusionne. Une PR externe
est relue par le mainteneur ; elle passe les mêmes portes de CI que le reste du code.

**Support.** Aucun engagement de support ni de rétroportage : voir [`SUPPORT.md`](SUPPORT.md).

**Continuité.** Si le mainteneur s'arrête, le code reste sous Apache-2.0 et les images publiées restent
reconstructibles depuis le dépôt (Dockerfiles, `uv.lock`, `package-lock.json`). Toute reprise par un tiers
se fait par fork ; aucun compte ni service propriétaire n'est nécessaire au build.

## English

**Who decides.** GeoStudio has one maintainer, Tanguy Lenen (`@tlenenao`), who sets direction, merges and
releases. Structural decisions are written down: roadmap (`docs/vision/`), architecture decision records
(`docs/adr/`).

**How code is written.** Most code is written by AI agents (Claude) driven by the maintainer, under public
safeguards: per-task and final reviews, mandatory tests, CI gates. See [`docs/PROCESSUS.md`](docs/PROCESSUS.md).

**Human contributions.** Pull requests are welcome (D12). Every commit of an external pull request must
carry a `Signed-off-by:` line (DCO, [developercertificate.org](https://developercertificate.org)):
`git commit -s`. Agent commits of the internal `dev` to `main` flow (`Co-Authored-By` trailer) are not
subject to this check: they are the maintainer's responsibility, who reviews and merges them. External PRs
are reviewed by the maintainer and pass the same CI gates as all other code.

**Support.** No support commitment and no backports: see [`SUPPORT.md`](SUPPORT.md).

**Continuity.** If the maintainer stops, the code stays Apache-2.0 and published images remain rebuildable
from the repository. Anyone may continue the project by forking it; no proprietary account or service is
needed to build it.
