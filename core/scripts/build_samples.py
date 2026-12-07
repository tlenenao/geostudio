# SPDX-License-Identifier: Apache-2.0
"""UX-05 : génère les jeux d'exemple FICTIFS de app/starter/data (aucune donnée réelle).

Déterministe (graine fixe) : `test_starter_samples.py` vérifie que les fichiers versionnés sont
exactement la sortie de ce script. Régénérer : `cd core && uv run python -m scripts.build_samples`.
"""

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "app" / "starter" / "data"
WEST, SOUTH, STEP = 4.70, 45.65, 0.05  # emprise fictive (vallée du Rhône), 6 x 6 cellules
SECTORS = ["Val-Nord", "Val-Centre", "Val-Sud"]


def _hexagon(cx: float, cy: float, r: float) -> list[list[float]]:
    ring = [
        [
            round(cx + r * math.cos(math.radians(60 * k)), 6),
            round(cy + r * 0.7 * math.sin(math.radians(60 * k)), 6),
        ]
        for k in range(6)
    ]
    return [*ring, ring[0]]


def _fc(features: list[dict]) -> dict:
    return {"type": "FeatureCollection", "features": features}


def communes(rng: random.Random) -> dict:
    features = []
    for row in range(6):
        for col in range(6):
            n = row * 6 + col + 1
            population = rng.randint(800, 42000)
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "nom": f"Commune {n:02d}",
                        "departement": SECTORS[col // 2],
                        "population": population,
                        "superficie_km2": round(rng.uniform(4, 30), 1),
                        "budget_eur": population * rng.randint(900, 1400),
                    },
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            _hexagon(
                                WEST + col * STEP + STEP / 2,
                                SOUTH + row * STEP + STEP / 2,
                                STEP / 2,
                            )
                        ],
                    },
                }
            )
    return _fc(features)


def _point(rng: random.Random) -> dict:
    return {
        "type": "Point",
        "coordinates": [
            round(rng.uniform(WEST, WEST + 6 * STEP), 6),
            round(rng.uniform(SOUTH, SOUTH + 6 * STEP), 6),
        ],
    }


def incidents(rng: random.Random, n: int = 240) -> dict:
    labels = {
        "voirie": "Nid-de-poule",
        "eclairage": "Lampadaire éteint",
        "proprete": "Dépôt sauvage",
        "espaces_verts": "Arbre tombé",
    }
    features = []
    for i in range(1, n + 1):
        categorie = rng.choice(sorted(labels))
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "titre": f"{labels[categorie]} n°{i}",
                    "categorie": categorie,
                    "statut": rng.choices(["ouvert", "en_cours", "clos"], weights=[3, 2, 5])[0],
                    "date_signalement": (
                        date(2026, 1, 1) + timedelta(days=rng.randint(0, 330))
                    ).isoformat(),
                    "cout_eur": rng.randint(50, 8000),
                },
                "geometry": _point(rng),
            }
        )
    return _fc(features)


def chantiers(rng: random.Random, n: int = 60) -> dict:
    features = []
    for i in range(1, n + 1):
        statut = rng.choice(["prevu", "en_cours", "termine"])
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "nom": f"Chantier {i:02d}",
                    "statut": statut,
                    "avancement_pct": {"prevu": 0, "termine": 100}.get(statut, rng.randint(5, 95)),
                    "budget_eur": rng.randint(20, 900) * 1000,
                    "date_debut": (
                        date(2026, 1, 5) + timedelta(days=rng.randint(0, 300))
                    ).isoformat(),
                },
                "geometry": _point(rng),
            }
        )
    return _fc(features)


def render() -> dict[str, str]:
    rng = random.Random(20261206)
    out = {}
    for name, build in (("communes", communes), ("incidents", incidents), ("chantiers", chantiers)):
        out[name] = json.dumps(build(rng), ensure_ascii=False, separators=(",", ":")) + "\n"
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in render().items():
        (OUT / f"{name}.geojson").write_text(text, encoding="utf-8")
        print(f"{name}.geojson : {len(text) // 1024} Ko")


if __name__ == "__main__":
    main()
