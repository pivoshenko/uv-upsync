#!/usr/bin/env python3
"""Module that contains a tiny PEP 691 package index with hand-built wheels for verification runs.

The catalog is fixed so every verification run sees the same versions: `latest`
on PyPI moves, these never do. Both uv-upsync (version discovery) and `uv lock`
(resolution) read the same index once the fixture's `[[tool.uv.index]]` points
at it, which is exactly how a user with a private index runs the tool.

Usage: fixture_index.py <state-dir>
Writes <state-dir>/index/ (wheels), <state-dir>/port and serves until killed.
"""

from __future__ import annotations

import sys
import json
import base64
import hashlib
import pathlib
import zipfile

from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer


# name -> {version: [Requires-Dist, ...]}
CATALOG: dict[str, dict[str, list[str]]] = {
    "alpha": {"1.0.0": [], "1.1.0": [], "1.2.0": [], "2.0.0": [], "2.1.0rc1": []},
    "bravo": {"1.0.0": [], "1.4.0": [], "1.5.2": []},
    "pinned": {"1.0.0": [], "1.1.0": []},
    "widget": {"1.0.0": [], "1.5.0": [], "1.9.0": [], "2.0.0": []},
    "gadget": {"1.0.0": ["widget<2"]},
    "tooling": {"0.1.0": [], "0.3.0": []},
}

JSON_TYPE = "application/vnd.pypi.simple.v1+json"


def _record_hash(data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
    return f"sha256={digest.decode()}"


def build_wheel(
    out_dir: pathlib.Path, name: str, version: str, requires: list[str]
) -> pathlib.Path:
    dist_info = f"{name}-{version}.dist-info"
    module = f"{name}/__init__.py"
    files = {
        module: f'__version__ = "{version}"\n'.encode(),
        f"{dist_info}/METADATA": "\n".join(
            ["Metadata-Version: 2.1", f"Name: {name}", f"Version: {version}"]
            + [f"Requires-Dist: {req}" for req in requires]
            + [""],
        ).encode(),
        f"{dist_info}/WHEEL": (
            b"Wheel-Version: 1.0\nGenerator: verify-uv-upsync\nRoot-Is-Purelib: true\n"
            b"Tag: py3-none-any\n"
        ),
    }
    record_lines = [f"{path},{_record_hash(data)},{len(data)}" for path, data in files.items()]
    record_lines.append(f"{dist_info}/RECORD,,")
    files[f"{dist_info}/RECORD"] = ("\n".join(record_lines) + "\n").encode()

    wheel = out_dir / f"{name}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            # Fixed timestamp keeps the wheel bytes, and so its hash, identical across runs
            info = zipfile.ZipInfo(path, date_time=(2020, 1, 1, 0, 0, 0))
            archive.writestr(info, data)
    return wheel


def build_index(index_dir: pathlib.Path) -> dict[str, dict[str, object]]:
    index_dir.mkdir(parents=True, exist_ok=True)
    pages: dict[str, dict[str, object]] = {}
    for name, releases in CATALOG.items():
        files = []
        for version, requires in releases.items():
            wheel = build_wheel(index_dir, name, version, requires)
            files.append(
                {
                    "filename": wheel.name,
                    "url": f"/files/{wheel.name}",
                    "hashes": {"sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()},
                },
            )
        pages[name] = {
            "meta": {"api-version": "1.1"},
            "name": name,
            "versions": list(releases),
            "files": files,
        }
    return pages


def make_handler(index_dir: pathlib.Path, pages: dict[str, dict[str, object]]) -> type:
    class Handler(BaseHTTPRequestHandler):
        head_only = False

        def do_HEAD(self) -> None:
            # uv probes wheels with HEAD before a range request for their metadata
            self.head_only = True
            self.do_GET()

        def do_GET(self) -> None:
            match [part for part in self.path.split("?")[0].split("/") if part]:
                case ["health"]:
                    self._send(200, "text/plain", b"ok\n")
                case ["simple"]:
                    projects = [{"name": name} for name in pages]
                    body = {"meta": {"api-version": "1.1"}, "projects": projects}
                    self._send(200, JSON_TYPE, json.dumps(body).encode())
                case ["simple", name] if name in pages:
                    self._send(200, JSON_TYPE, json.dumps(pages[name]).encode())
                case ["files", filename] if (index_dir / filename).is_file():
                    wheel = (index_dir / filename).read_bytes()
                    self._send(200, "application/octet-stream", wheel)
                case _:
                    self._send(404, "text/plain", b"not found\n")

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not self.head_only:
                self.wfile.write(body)

        def log_request(self, code: int | str = "-", size: int | str = "-") -> None:  # noqa: ARG002
            # One line per request, so drive can slice the log into per-run evidence
            sys.stderr.write(f"{self.command} {self.path} -> {code}\n")

    return Handler


def main() -> None:
    state_dir = pathlib.Path(sys.argv[1])
    index_dir = state_dir / "index"
    pages = build_index(index_dir)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(index_dir, pages))
    (state_dir / "port").write_text(str(server.server_address[1]))
    server.serve_forever()


if __name__ == "__main__":
    main()
