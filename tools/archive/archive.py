#!/usr/bin/env python3
"""Keychron Launcher archive crawler (Phase 1).

Mirrors everything launcher.keychron.com serves that the app can reach:
entry bundles, ALL webpack lazy chunks (parsed from the runtime chunk map),
static assets referenced by JS/CSS, and the full i18n locale set. Device
JSONs and other runtime-constructed URLs are pulled from
discovered-urls.txt (populated by catalog discovery).

Idempotent: conditional GETs (ETag/Last-Modified) skip unchanged files;
re-running updates the manifest in place. Stdlib only — run with plain
python3, no dependencies.

Usage:
    python3 tools/archive/archive.py            # full .com mirror
    python3 tools/archive/archive.py --cn       # .cn static assets only (Tier 2)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_DIR = REPO_ROOT / "archive"
STATE_FILE = ARCHIVE_DIR / ".crawl-state.json"
MANIFEST_FILE = ARCHIVE_DIR / "MANIFEST.tsv"
DISCOVERED_FILE = Path(__file__).parent / "discovered-urls.txt"

HOSTS = {
    "com": "https://launcher.keychron.com",
    "cn": "https://launcher.keychron.cn",
}
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) keychron-launcher-archiver/1.0"
NOT_FOUND_SIGNATURE = b"<title>404</title>"
# Asset references to hunt for inside JS/CSS bundles.
ASSET_RE = re.compile(
    rb"""["'`]((?:assets|static)/[A-Za-z0-9._/-]+"""
    rb"""|[A-Za-z0-9_-]+\.(?:css|js|png|svg|jpg|jpeg|gif|webp|ico|woff2?|ttf|eot))["'`]"""
)
SAME_HOST_CHUNK_RE = re.compile(rb'(\d+):"([0-9a-f]{16})"')

@dataclass
class FetchResult:
    """Outcome of fetching one URL, ready for manifest recording."""

    url: str
    path: str
    status: str  # ok | 304 | missing | error
    sha256: str = ""
    bytes: int = 0
    category: str = "other"
    etag: str = ""
    last_modified: str = ""


@dataclass
class Crawler:
    """Stateful crawler: fetch queue, conditional-GET state, manifest rows."""

    host_key: str
    base_url: str
    results: list[FetchResult] = field(default_factory=list)
    state: dict = field(default_factory=dict)
    seen: set = field(default_factory=set)

    # -- fetching ---------------------------------------------------------
    def fetch(self, url: str, category: str) -> FetchResult | None:
        """Fetch one URL (conditionally if state allows); None if already queued."""
        if url in self.seen:
            return None
        self.seen.add(url)
        path = self.local_path(url)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        prev = self.state.get(url, {})
        if prev.get("etag"):
            req.add_header("If-None-Match", prev["etag"])
        if prev.get("last_modified"):
            req.add_header("If-Modified-Since", prev["last_modified"])
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
                etag = resp.headers.get("ETag", "")
                last_mod = resp.headers.get("Last-Modified", "")
        except urllib.error.HTTPError as err:
            if err.code == 304:
                data = path.read_bytes() if path.exists() else b""
                return FetchResult(url, path, "304",
                                   sha256=hashlib.sha256(data).hexdigest(),
                                   bytes=len(data), category=category,
                                   etag=prev.get("etag", ""), last_modified=prev.get("last_modified", ""))
            return FetchResult(url, path, f"error:{err.code}", category=category)
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            print(f"  ! {url} -> {err}", file=sys.stderr)
            return None
        if NOT_FOUND_SIGNATURE in body[:512]:
            return FetchResult(url, path, "missing", category=category)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        self.state[url] = {"etag": etag, "last_modified": last_mod}
        return FetchResult(url, path, "ok",
                           sha256=hashlib.sha256(body).hexdigest(),
                           bytes=len(body), category=category,
                           etag=etag, last_modified=last_mod)

    def fetch_many(self, urls: dict[str, str]) -> None:
        """Fetch a {url: category} map with a small thread pool."""
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = {pool.submit(self.fetch, u, c): u for u, c in urls.items()}
            for fut in concurrent.futures.as_completed(futures):
                res = fut.result()
                if res:
                    self.results.append(res)

    def local_path(self, url: str) -> Path:
        """Map a URL onto archive/<host_key>/<url-path>; '/' means index.html.

        Off-host discovered URLs (e.g. firmware on a CDN) land under
        archive/external/<netloc>/<path> so attribution stays honest.
        """
        parsed = urlparse(url)
        if parsed.netloc and parsed.netloc not in (urlparse(self.base_url).netloc,
                                                   urlparse(HOSTS["com"]).netloc,
                                                   urlparse(HOSTS["cn"]).netloc):
            rel = parsed.path.lstrip("/")
            return ARCHIVE_DIR / "external" / parsed.netloc / rel
        rel = parsed.path.lstrip("/") or "index.html"
        return ARCHIVE_DIR / self.host_key / rel

    # -- discovery ----------------------------------------------------------
    def discover_from_html(self, html: bytes) -> dict[str, str]:
        """Extract script/link/img references from index.html."""
        urls: dict[str, str] = {}
        for m in re.finditer(rb'(?:src|href)="([^"]+)"', html):
            ref = m.group(1).decode()
            if ref.startswith(("http", "data:", "#")) or "googletagmanager" in ref:
                continue
            urls[urljoin(self.base_url + "/", ref)] = "entry-asset"
        return urls

    def discover_chunks(self, runtime_js: bytes) -> dict[str, str]:
        """Parse the webpack runtime chunk map into lazy-chunk URLs.

        The runtime builds chunk names as {id}.{hash}.js, with id 76 special-
        cased to 'common.{hash}.js'. wget cannot see these; this is the
        deterministic list Phase 1 needs.
        """
        urls: dict[str, str] = {}
        for chunk_id, chunk_hash in SAME_HOST_CHUNK_RE.findall(runtime_js):
            name = f"common.{chunk_hash.decode()}.js" if chunk_id == b"76" \
                else f"{chunk_id.decode()}.{chunk_hash.decode()}.js"
            urls[urljoin(self.base_url + "/", name)] = "chunk"
        return urls

    def discover_from_bundles(self, bodies: dict[str, bytes]) -> dict[str, str]:
        """Scan JS/CSS bodies for same-host asset references."""
        urls: dict[str, str] = {}
        host_prefix = self.base_url.encode()
        for _url, body in bodies.items():
            for m in ASSET_RE.finditer(body):
                ref = m.group(1).decode(errors="ignore")
                if ref.endswith((".js", ".css")) and "/" not in ref:
                    urls[urljoin(self.base_url + "/", ref)] = "asset"
                elif ref.startswith(("assets/", "static/")):
                    urls[urljoin(self.base_url + "/", ref)] = "asset"
            for m in re.finditer(rb'https?://[A-Za-z0-9._/-]+', body):
                if m.group(0).startswith(host_prefix):
                    urls[m.group(0).decode()] = "asset"
        return urls

    def discover_langs(self, main_js: bytes) -> list[str]:
        """Extract the supported-language list embedded in main.js."""
        start = main_js.find(b"langs:[{label:")
        if start < 0:
            return []
        bracket = main_js.find(b"[", start)
        depth, end = 0, bracket
        for i in range(bracket, len(main_js)):
            if main_js[i:i + 1] == b"[":
                depth += 1
            elif main_js[i:i + 1] == b"]":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        return [v.decode() for v in re.findall(rb'value:"([^"]+)"', main_js[bracket:end + 1])]

    # -- manifest -----------------------------------------------------------
    def write_manifest(self) -> None:
        """Write MANIFEST.tsv, merging rows from previous runs."""
        old: dict[str, list] = {}
        if MANIFEST_FILE.exists():
            for line in MANIFEST_FILE.read_text().splitlines()[1:]:
                cols = line.split("\t")
                if len(cols) >= 3:
                    old[cols[1]] = cols
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        header = ["host", "url", "path", "sha256", "bytes", "status",
                  "fetched_at", "etag", "last_modified", "category"]
        lines = ["\t".join(header)]
        for res in self.results:
            rel = res.path.relative_to(ARCHIVE_DIR).as_posix()
            host = urlparse(res.url).netloc or self.host_key
            fetched = now if res.status in ("ok", "304") else old.get(res.url, [""] * 7)[6]
            lines.append("\t".join([host, res.url, rel, res.sha256,
                                    str(res.bytes), res.status, fetched,
                                    res.etag, res.last_modified, res.category]))
        for url, cols in old.items():
            if not any(r.url == url for r in self.results):
                lines.append("\t".join(cols))
        MANIFEST_FILE.write_text("\n".join(lines) + "\n")

    def load_state(self) -> None:
        """Load conditional-GET state (ETags/Last-Modified) from disk."""
        if STATE_FILE.exists():
            self.state = json.loads(STATE_FILE.read_text())

    def save_state(self) -> None:
        """Persist conditional-GET state."""
        STATE_FILE.write_text(json.dumps(self.state, indent=1))

    # -- orchestration -------------------------------------------------------
    def run_full_mirror(self) -> None:
        """Mirror launcher.keychron.com: entry, runtime, chunks, assets, i18n."""
        self.load_state()
        # Off-host discovered URLs first (e.g. firmware blobs on a CDN).
        external = {u: c for u, c in self.load_discovered().items()
                    if urlparse(u).netloc not in (urlparse(self.base_url).netloc,
                                                  urlparse(HOSTS["com"]).netloc,
                                                  urlparse(HOSTS["cn"]).netloc)}
        if external:
            self.fetch_many(external)
        index = self.fetch(self.base_url + "/", "entry")
        if not index or index.status not in ("ok", "304"):
            sys.exit("fatal: could not fetch index.html")
        bodies = {index.url: (ARCHIVE_DIR / self.host_key / "index.html").read_bytes()}
        queue = self.discover_from_html(bodies[index.url])
        self.fetch_many(queue)
        for res in list(self.results):
            if res.category == "entry-asset" and res.status in ("ok", "304") and res.path.suffix == ".js":
                bodies[res.url] = res.path.read_bytes()
        runtime = next((r for r in self.results if "runtime." in r.url and r.status in ("ok", "304")), None)
        if runtime:
            bodies[runtime.url] = runtime.path.read_bytes()
            self.fetch_many(self.discover_chunks(bodies[runtime.url]))
        for res in list(self.results):
            if res.status in ("ok", "304") and res.path.suffix in (".js", ".css"):
                bodies[res.url] = res.path.read_bytes()
        self.fetch_many(self.discover_from_bundles(bodies))
        main_js = next((b for u, b in bodies.items() if "main." in u), b"")
        langs = self.discover_langs(main_js)
        self.fetch_many({f"{self.base_url}/static/i18n/{lang}.json": "i18n" for lang in langs})
        self.fetch_many(self.load_discovered())
        self.save_state()
        self.write_manifest()
        self.report()

    def run_cn_static(self) -> None:
        """Tier 2: mirror .cn static assets (i18n + discovered URLs) only."""
        self.load_state()
        main_matches = sorted((ARCHIVE_DIR / "com").glob("main.*.js"))
        langs = self.discover_langs(main_matches[-1].read_bytes()) if main_matches else []
        if not langs:
            print("warning: no langs found; run the .com mirror first", file=sys.stderr)
        queue = {f"{self.base_url}/static/i18n/{lang}.json": "i18n" for lang in langs}
        queue.update(self.load_discovered(host_filter="cn"))
        self.fetch_many(queue)
        self.save_state()
        self.write_manifest()
        self.report()

    def load_discovered(self, host_filter: str | None = None) -> dict[str, str]:
        """Read extra URLs from discovered-urls.txt, optionally by host."""
        urls: dict[str, str] = {}
        if not DISCOVERED_FILE.exists():
            return urls
        for line in DISCOVERED_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parsed = urlparse(line)
            if host_filter and parsed.netloc != HOSTS[host_filter]:
                continue
            category = ("device-json" if "/device/" in parsed.path
                        else "i18n" if "/i18n/" in parsed.path
                        else "firmware-meta" if "firmware" in parsed.path
                        else "discovered")
            urls[line] = category
        return urls

    def report(self) -> None:
        """Print a summary of this run."""
        counts: dict[str, int] = {}
        for res in self.results:
            counts[res.status.split(":")[0]] = counts.get(res.status.split(":")[0], 0) + 1
        print(f"[{self.host_key}] " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cn", action="store_true", help="mirror .cn static assets only")
    args = parser.parse_args()
    key = "cn" if args.cn else "com"
    crawler = Crawler(host_key=key, base_url=HOSTS[key])
    ARCHIVE_DIR.mkdir(exist_ok=True)
    if args.cn:
        crawler.run_cn_static()
    else:
        crawler.run_full_mirror()


if __name__ == "__main__":
    main()