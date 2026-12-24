#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Vérifie que toutes les images de la matrice `_build-and-push.yml`
existent réellement sur GHCR sous un tag donné — cf.
core/tests/test_check_published_images.py pour le contexte (geostudio-
titiler, déclaré dans la matrice mais jamais publié, trouvé en
déploiement réel). Fonctionne sans secret pour un package public
(le token d'échange OAuth2 de Docker Distribution ne nécessite aucune
authentification dans ce cas) ; si la variable d'environnement
GITHUB_TOKEN est présente, elle est envoyée en Basic auth sur l'endpoint
de token — nécessaire pour distinguer une image jamais publiée d'une
image publiée mais encore privée (GHCR crée tout nouveau package en
visibilité privée par défaut ; les deux cas renvoient le même 403 en
anonyme, vérifié empiriquement contre le vrai registre)."""

import argparse
import base64
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
BUILD_AND_PUSH = REPO / ".github/workflows/_build-and-push.yml"
OWNER = "tlenenao"


def release_images() -> list[str]:
    doc = yaml.safe_load(BUILD_AND_PUSH.read_text())
    matrix = doc["jobs"]["build-and-push"]["strategy"]["matrix"]["include"]
    return [entry["image"] for entry in matrix]


def release_platforms() -> dict[str, set[str]]:
    """Plateformes déclarées par image dans la matrice (R02 : arm64 vérifié, pas supposé)."""
    doc = yaml.safe_load(BUILD_AND_PUSH.read_text())
    matrix = doc["jobs"]["build-and-push"]["strategy"]["matrix"]["include"]
    return {entry["image"]: set(entry["platforms"].split(",")) for entry in matrix}


def _fetch_token(image: str) -> str:
    url = f"https://ghcr.io/token?service=ghcr.io&scope=repository:{OWNER}/{image}:pull"
    request = urllib.request.Request(url)  # noqa: S310
    github_token = os.environ.get("GITHUB_TOKEN")
    if github_token:
        actor = os.environ.get("GITHUB_ACTOR", OWNER)
        credentials = base64.b64encode(f"{actor}:{github_token}".encode()).decode()
        request.add_header("Authorization", f"Basic {credentials}")
    with urllib.request.urlopen(request, timeout=10) as resp:  # noqa: S310
        return json.load(resp)["token"]


def image_exists(image: str, tag: str) -> bool:
    try:
        token = _fetch_token(image)
    except (urllib.error.URLError, KeyError, json.JSONDecodeError):
        return False
    request = urllib.request.Request(  # noqa: S310
        f"https://ghcr.io/v2/{OWNER}/{image}/manifests/{tag}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.oci.image.index.v1+json",
        },
        method="HEAD",
    )
    try:
        with urllib.request.urlopen(request, timeout=10):  # noqa: S310
            return True
    except urllib.error.URLError:
        return False


# ADR 0014 : identité du workflow signataire (cert keyless Fulcio, journal Rekor).
IDENTITY_REGEXP = r"^https://github.com/tlenenao/geostudio/\.github/workflows/"
OIDC_ISSUER = "https://token.actions.githubusercontent.com"


def resolve_digest(image: str, tag: str) -> str | None:
    """Digest du manifeste publié sous `tag` (en-tête Docker-Content-Digest)."""
    try:
        token = _fetch_token(image)
    except (urllib.error.URLError, KeyError, json.JSONDecodeError):
        return None
    request = urllib.request.Request(  # noqa: S310
        f"https://ghcr.io/v2/{OWNER}/{image}/manifests/{tag}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.oci.image.index.v1+json, "
            "application/vnd.docker.distribution.manifest.list.v2+json, "
            "application/vnd.oci.image.manifest.v1+json",
        },
        method="HEAD",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:  # noqa: S310
            return resp.headers.get("Docker-Content-Digest")
    except urllib.error.URLError:
        return None


def cosign_verify(image: str, digest: str) -> bool:
    """Vraie vérification cryptographique : exige le binaire `cosign` (installé en CI)."""
    result = subprocess.run(  # noqa: S603
        [
            "cosign",
            "verify",
            "--certificate-identity-regexp",
            IDENTITY_REGEXP,
            "--certificate-oidc-issuer",
            OIDC_ISSUER,
            f"ghcr.io/{OWNER}/{image}@{digest}",
        ],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def _attestation_verify(image: str, digest: str, predicate_type: str) -> bool:
    """Attestation `predicate_type` émise par ce dépôt pour ce digest (exige `gh` et un jeton
    GH_TOKEN/GITHUB_TOKEN avec `attestations: read`)."""
    result = subprocess.run(  # noqa: S603
        [
            "gh",
            "attestation",
            "verify",
            f"oci://ghcr.io/{OWNER}/{image}@{digest}",
            "--repo",
            f"{OWNER}/geostudio",
            "--predicate-type",
            predicate_type,
        ],
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def provenance_verify(image: str, digest: str) -> bool:
    """M01 : provenance SLSA v1."""
    return _attestation_verify(image, digest, "https://slsa.dev/provenance/v1")


def sbom_verify(image: str, digest: str) -> bool:
    """M02 : SBOM CycloneDX (type de prédicat posé par actions/attest, src/sbom.ts)."""
    return _attestation_verify(image, digest, "https://cyclonedx.org/bom")


def check_signatures(
    images: list[str], tag: str, *, resolver=None, verifier=cosign_verify
) -> list[str]:
    """Images dont la signature est invalide ; vérifiée par digest, jamais par tag.
    Un digest introuvable compte comme non signé."""
    resolver = resolver or resolve_digest
    bad = []
    for image in images:
        digest = resolver(image, tag)
        if not digest or not verifier(image, digest):
            bad.append(image)
    return bad


def platforms_of_index(index: dict) -> set[str]:
    """`os/arch` d'un index multi-arch, sans les attestations buildx (`unknown/unknown`)."""
    return {
        f"{m['platform']['os']}/{m['platform']['architecture']}"
        for m in index.get("manifests", [])
        if m.get("platform", {}).get("os", "unknown") != "unknown"
    }


def published_platforms(image: str, tag: str) -> set[str]:
    try:
        token = _fetch_token(image)
        request = urllib.request.Request(  # noqa: S310
            f"https://ghcr.io/v2/{OWNER}/{image}/manifests/{tag}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.oci.image.index.v1+json, "
                "application/vnd.docker.distribution.manifest.list.v2+json",
            },
        )
        with urllib.request.urlopen(request, timeout=10) as resp:  # noqa: S310
            return platforms_of_index(json.load(resp))
    except (urllib.error.URLError, KeyError, json.JSONDecodeError):
        return set()


def check_platforms(
    expected: dict[str, set[str]], tag: str, *, fetcher=published_platforms
) -> list[str]:
    """Images publiées sans toutes leurs plateformes déclarées, avec celles qui manquent."""
    bad = []
    for image, want in expected.items():
        missing = want - fetcher(image, tag)
        if missing:
            bad.append(f"{image} ({', '.join(sorted(missing))})")
    return bad


def check_all(images: list[str], tag: str, *, checker=image_exists) -> list[str]:
    return [image for image in images if not checker(image, tag)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="Tag à vérifier sur ghcr.io/tlenenao/<image>")
    parser.add_argument(
        "--verify-signatures",
        action="store_true",
        help="Vérifie aussi la signature cosign keyless de chaque image (ADR 0014)",
    )
    parser.add_argument(
        "--verify-provenance",
        action="store_true",
        help="Vérifie aussi l'attestation de provenance SLSA de chaque image (M01)",
    )
    parser.add_argument(
        "--verify-sbom",
        action="store_true",
        help="Vérifie aussi l'attestation SBOM CycloneDX de chaque image (M02, release seulement)",
    )
    args = parser.parse_args()

    images = release_images()
    missing = check_all(images, args.tag, checker=image_exists)

    if missing:
        print(
            f"✗ {len(missing)}/{len(images)} image(s) absente(s) sous le tag "
            f"'{args.tag}' : {', '.join(missing)}",
            file=sys.stderr,
        )
        return 1

    print(f"✓ Les {len(images)} images existent sous le tag '{args.tag}'.")

    incomplete = check_platforms(release_platforms(), args.tag)
    if incomplete:
        print(
            f"✗ {len(incomplete)}/{len(images)} image(s) sans toutes les plateformes "
            f"déclarées sous le tag '{args.tag}' : {'; '.join(incomplete)}",
            file=sys.stderr,
        )
        return 1
    print(f"✓ Les {len(images)} images portent toutes leurs plateformes déclarées.")

    if args.verify_signatures:
        unsigned = check_signatures(images, args.tag)
        if unsigned:
            print(
                f"✗ {len(unsigned)}/{len(images)} image(s) non signée(s) ou signature "
                f"invalide sous le tag '{args.tag}' : {', '.join(unsigned)}",
                file=sys.stderr,
            )
            return 1
        print(f"✓ Les {len(images)} images portent une signature cosign valide.")

    if args.verify_provenance:
        bad = check_signatures(images, args.tag, verifier=provenance_verify)
        if bad:
            print(
                f"✗ {len(bad)}/{len(images)} image(s) sans provenance SLSA valide sous le tag "
                f"'{args.tag}' : {', '.join(bad)}",
                file=sys.stderr,
            )
            return 1
        print(f"✓ Les {len(images)} images portent une provenance SLSA valide.")

    if args.verify_sbom:
        bad = check_signatures(images, args.tag, verifier=sbom_verify)
        if bad:
            print(
                f"✗ {len(bad)}/{len(images)} image(s) sans SBOM CycloneDX attesté sous le tag "
                f"'{args.tag}' : {', '.join(bad)}",
                file=sys.stderr,
            )
            return 1
        print(f"✓ Les {len(images)} images portent un SBOM CycloneDX attesté.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
