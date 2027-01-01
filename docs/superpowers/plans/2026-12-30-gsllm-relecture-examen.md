# gsllm : relire, examiner, contre-expertiser — plan

Spec : `docs/superpowers/specs/2026-12-30-gsllm-relecture-examen-design.md`.

- [x] T1 Retirer la rotation et le triage automatiques (`jobs.py`, `runtime.py`, `cli.py`) ; test : un passage au repos ne
      met rien en file.
- [x] T2 Journal des appels du panel et compte rendu (`journal.py`) ; tests : version, fichiers, modèle, pannes, texte
      neutralisé.
- [x] T3 30 cas annotés (`bench/cases.json`) et examen (`exam.py`) ; tests : seuils, modèle complaisant refusé, panne
      sans effet, version.
- [x] T4 Contre-expertise (`exam.refute`) ; tests : modèle admis seul, une issue par passage, code réel, rien de publié.
- [x] T5 Veille des catalogues (`watch.py`) ; tests : référence, écarts, une fois par jour, aucune clé d'un fournisseur
      désactivé.
- [x] T6 ADR 0041, runbook, README, livre et historique.
- [x] T7 Passage réel 52654287449 : 12 lots relus, examen commencé, rien de publié.
