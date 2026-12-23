# SPDX-License-Identifier: Apache-2.0
"""Client Python de l'API du cœur GeoStudio (X02). Bibliothèque standard seule.

Les méthodes sont générées depuis l'OpenAPI (`_operations.py`) ; ce module porte le transport."""

import json
import uuid
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ._operations import Operations, __version__

__all__ = ["ApiError", "Client", "__version__"]


class ApiError(Exception):
    """Réponse HTTP >= 400 ; `problem` = corps RFC 7807 décodé (ou texte brut)."""

    def __init__(self, status: int, problem: Any) -> None:
        super().__init__(f"HTTP {status}: {problem}")
        self.status = status
        self.problem = problem


class _NoRedirect(HTTPRedirectHandler):
    # Une redirection suivie renverrait le jeton Bearer, éventuellement vers un autre hôte.
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _multipart(files: dict[str, Any]) -> tuple[bytes, str]:
    """Valeur = str/bytes (champ) ou (nom_de_fichier, contenu[, type MIME]) (fichier)."""
    boundary = uuid.uuid4().hex
    out = b""
    for name, value in files.items():
        disposition = f'form-data; name="{name}"'
        ctype = ""
        if isinstance(value, tuple):
            filename, value, *rest = value
            disposition += f'; filename="{filename}"'
            ctype = f"Content-Type: {rest[0] if rest else 'application/octet-stream'}\r\n"
        data = value if isinstance(value, bytes) else _text(value).encode()
        head = f"--{boundary}\r\nContent-Disposition: {disposition}\r\n{ctype}\r\n"
        out += head.encode() + data + b"\r\n"
    return out + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


class Client(Operations):
    """`Client("https://geostudio.example", token="gsk_…").list_items_v1_items_get()`."""

    def __init__(self, base_url: str, token: str | None = None, timeout: float = 30.0) -> None:
        if urlsplit(base_url).scheme not in ("http", "https"):
            raise ValueError("base_url doit être une URL http(s)")
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._opener = build_opener(_NoRedirect)

    def _request(
        self,
        method: str,
        route: str,
        /,
        *,
        body: Any = None,
        files: dict[str, Any] | None = None,
        **groups: dict[str, Any],
    ) -> Any:
        params = {k: quote(_text(v), safe="") for k, v in groups.get("path", {}).items()}
        url = self.base_url + route.format(**params)
        query = [  # une liste = clé répétée (`?keyword=a&keyword=b`, convention FastAPI)
            (k, _text(item))
            for k, v in groups.get("query", {}).items()
            if v is not None
            for item in (v if isinstance(v, list) else [v])
        ]
        if query:
            url += "?" + urlencode(query)
        headers = {k: _text(v) for k, v in groups.get("header", {}).items() if v is not None}
        headers["Accept"] = "application/json"
        headers["User-Agent"] = f"geostudio-client/{__version__}"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = None
        if files is not None:
            data, headers["Content-Type"] = _multipart(files)
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                return _decode(response.headers.get("Content-Type", ""), response.read())
        except HTTPError as error:
            raise ApiError(
                error.code, _decode(error.headers.get("Content-Type", ""), error.read())
            ) from None


def _decode(ctype: str, raw: bytes) -> Any:
    if raw and "json" in ctype:
        return json.loads(raw)
    return raw
