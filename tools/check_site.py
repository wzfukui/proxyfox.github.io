#!/usr/bin/env python3
"""Offline checks for the translated static site. Requires Python 3.9+."""
import argparse
import hashlib
import json
import re
import subprocess
from zipfile import ZipFile
from collections import Counter, defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, unquote, urljoin, urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
ORIGIN = "https://proxyfox.io"
LANGS = "zh-CN en zh-TW ja ko es pt-BR de fr ru vi id".split()
ROUTES = [
    "", "privacy.html", "product-facts/", "compare/switchyomega-alternative/",
    "guides/chrome-local-proxy/", "guides/chrome-proxy-authentication-407/",
    "guides/chrome-proxy-not-working/", "guides/chrome-proxy-switcher/",
    "guides/http-https-socks5-vpn/", "guides/proxy-bypass-list/",
    "guides/socks5-proxy-chrome/",
]
PUBLIC, CANDIDATE = "1.4.3", "1.4.5"
ZIP = f"/download/proxyfox-v{CANDIDATE}.zip"
ERROR_PAGE = "404.html"
READER = {"/gsc-reader/", "/gsc-reader/privacy/", "/gsc-reader/terms/"}
ERRORS = []


def path(lang, route):
    return ("/" if lang == "zh-CN" else f"/{lang.lower()}/") + route


def local(url_path):
    return DOCS / (url_path.lstrip("/") + ("index.html" if url_path.endswith("/") else ""))


def alternates(route):
    urls = {lang: ORIGIN + path(lang, route) for lang in LANGS}
    urls["x-default"] = urls["en"]
    return urls


def require(condition, page, message):
    if not condition:
        ERRORS.append(f"{page}  {message}")


class Page(HTMLParser):
    def __init__(self, file):
        super().__init__()
        self.tags = defaultdict(list)
        self.text = defaultdict(list)
        self.current = None
        self.graph = []
        self.feed(file.read_text(encoding="utf-8"))
        self.close()
        self.ids = [a["id"] for group in self.tags.values() for a in group if "id" in a]

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags[tag].append(a)
        self.current = "ld" if a.get("type") == "application/ld+json" else tag

    def handle_endtag(self, tag):
        self.current = None

    def handle_data(self, text):
        if self.current == "ld":
            self.graph.extend(json.loads(text)["@graph"])
        elif self.current != "script" and text.strip():
            self.text[self.current].append(text.strip())

    def links(self):
        for tag, key in (("a", "href"), ("link", "href"), ("img", "src"), ("script", "src")):
            for attrs in self.tags[tag]:
                if key in attrs:
                    yield tag, attrs, attrs[key]


def check_page(pages, lang, route, checksum, store_locales):
    here = path(lang, route)
    page = pages[here]
    tags = page.tags
    canonical = ORIGIN + here
    require([el.get("lang") for el in tags["html"]] == [lang], here, "html lang")
    require(len(page.ids) == len(set(page.ids)), here, "duplicate id")
    for button in tags["button"]:
        if "aria-controls" in button:
            require(button["aria-controls"] in page.ids, here, "missing controlled panel")
    menu = [a for a in tags["a"] if "lang" in a and "hreflang" in a]
    require([(a["lang"], a["hreflang"], a["href"]) for a in menu] ==
            [(l, l, path(l, route)) for l in LANGS], here, "language switcher")
    require([a["lang"] for a in menu if a.get("aria-current") == "page"] == [lang],
            here, "current language")
    store = 0
    reachable = set()
    for tag, a, href in page.links():
        u = urlsplit(urljoin(canonical, href))
        if u.hostname == "chromewebstore.google.com":
            store += 1
            q = parse_qs(u.query)
            suffix = "zh" if lang == "zh-CN" else lang.lower()
            topic = route.strip("/").split("/")[-1].removesuffix(".html") or "home"
            require(q == {"utm_source": ["proxyfox.io"], "utm_medium": ["referral"],
                          "utm_campaign": [topic + "-" + suffix]}
                    and u.path == "/detail/proxyfox/ejgcljmgjglpeacggbhccbhhojjmkjci",
                    here, f"unexpected store link {href}")
        if u.hostname != "proxyfox.io":
            require(u.scheme in ("https", "mailto"), here, f"unexpected link {href}")
            continue
        dest = unquote(u.path)
        require(local(dest).is_file(), here, f"missing {href}")
        if dest in pages and tag == "a" and "hreflang" not in a:
            require(pages[dest].tags["html"][0]["lang"] == lang, here, f"wrong language {href}")
            reachable.add(dest)
        if u.fragment:
            require(dest in pages and unquote(u.fragment) in pages[dest].ids,
                    here, f"broken fragment {href}")

    meta = {m.get("name", m.get("property")): m.get("content") for m in tags["meta"]}
    if route == ERROR_PAGE:
        require(meta.get("robots") == "noindex", here, "404 must be noindex")
        return
    require(store > 0, here, "missing store link")
    require(len(tags["h1"]) == 1, here, "expected one h1")
    require([a["href"] for a in tags["link"] if a.get("rel") == "canonical"] == [canonical],
            here, "canonical")
    alts = [(a["hreflang"], a["href"]) for a in tags["link"] if a.get("rel") == "alternate"]
    require(sorted(alts) == sorted(alternates(route).items()), here, "alternate set")
    title = "".join(page.text["title"])
    desc = meta.get("description")
    require(title and desc and meta.get("og:url") == canonical and
            title == meta.get("og:title") == meta.get("twitter:title") and
            desc == meta.get("og:description") == meta.get("twitter:description"),
            here, "metadata")
    graph = {obj["@type"]: obj for obj in page.graph}
    main = page.graph[0] if page.graph else {}
    require(main.get("inLanguage") == lang and main.get("url") == canonical and
            main.get("name") == title and main.get("description") == desc, here, "JSON-LD")
    if route:
        items = graph.get("BreadcrumbList", {}).get("itemListElement", [])
        require(items and items[0]["item"] == ORIGIN + path(lang, "") and
                items[-1]["item"] == canonical, here, "breadcrumbs")
    if route in ("", "product-facts/"):
        require(graph.get("SoftwareApplication", {}).get("softwareVersion") == PUBLIC,
                here, "public version")
        visible = " ".join(t for group in page.text.values() for t in group)
        require(all("v" + v in visible for v in [PUBLIC, CANDIDATE]), here, "visible versions")
    if route in ("guides/chrome-local-proxy/", "guides/chrome-proxy-switcher/",
                 "guides/proxy-bypass-list/", "guides/socks5-proxy-chrome/"):
        note = any("locale-note" in p.get("class", "").split() for p in tags["p"])
        require(note == (lang not in store_locales), here, "check store language availability")
    if not route:
        require({path(lang, r) for r in ROUTES} <= reachable, here, "unreachable page")
        require(any(a.get("href") == ZIP for a in tags["a"]) and
                any(a.get("title") == checksum for a in tags["code"]), here, "ZIP / SHA-256")
        media = graph.get("MediaObject", {})
        require(media.get("contentUrl") == ORIGIN + ZIP and media.get("version") == CANDIDATE
                and media.get("sha256") == checksum, here, "candidate ZIP metadata")
        manifest = json.loads(local(path(lang, "site.webmanifest")).read_text(encoding="utf-8"))
        require(manifest.get("start_url") == here and manifest.get("lang") == lang,
                here, "manifest")
        require(len(graph.get("FAQPage", {}).get("mainEntity", [])) == 4, here, "FAQ")


def check_reader(pages):
    """OAuth disclosures are standalone and must stay outside the product site."""
    for here, page in pages.items():
        for _, _, href in page.links():
            target = urlsplit(urljoin(ORIGIN + here, href))
            if target.hostname == "proxyfox.io":
                require(not target.path.startswith("/gsc-reader/"), here, "unexpected Reader link")
    for here in sorted(READER):
        page = Page(local(here))
        robots = [m.get("content") for m in page.tags["meta"] if m.get("name") == "robots"]
        require(robots == ["noindex"], here, "expected noindex")
        require(not page.tags["script"] and not page.tags["nav"], here, "unexpected script or nav")
        links = {a["href"] for a in page.tags["a"]}
        require(READER - {here} <= links, here, "missing Reader disclosure link")
        for _, _, href in page.links():
            target = urlsplit(urljoin(ORIGIN + here, href))
            if target.hostname == "proxyfox.io":
                require(local(target.path).is_file(), here, f"missing {href}")


def check_sitemap():
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9",
          "x": "http://www.w3.org/1999/xhtml"}
    expected = {ORIGIN + path(l, r): alternates(r) for r in ROUTES for l in LANGS}
    found = []
    for entry in ElementTree.parse(DOCS / "sitemap.xml").findall("s:url", ns):
        url = entry.findtext("s:loc", namespaces=ns)
        found.append(url)
        date.fromisoformat(entry.findtext("s:lastmod", namespaces=ns))
        links = [(a.get("hreflang"), a.get("href")) for a in entry.findall("x:link", ns)]
        require(sorted(links) == sorted(expected.get(url, {}).items()), url, "sitemap alternates")
    require(sorted(found) == sorted(expected), "sitemap.xml", "unexpected URL set")


def check_diff(base, paths):
    modified = set(subprocess.check_output(
        ["git", "diff", "--name-only", base, "--", "docs"], cwd=ROOT, text=True).splitlines())
    for route in paths:
        langs = [l for l in LANGS if str(local(path(l, route)).relative_to(ROOT)) in modified]
        if langs and len(langs) != len(LANGS):
            require(False, route or "/", f"changed only in {', '.join(langs)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", help="also flag page families changed in fewer than 12 locales")
    args = parser.parse_args()
    paths = ROUTES + [ERROR_PAGE]
    files = {path(l, r): local(path(l, r)) for r in paths for l in LANGS}
    actual = {f for f in DOCS.rglob("*.html") if not re.fullmatch(r"google[0-9a-f]+\.html", f.name)}
    expected = set(files.values()) | {local(p) for p in READER}
    if actual != expected:
        raise SystemExit(f"Unexpected or missing HTML files: {actual ^ expected}")
    pages = {p: Page(f) for p, f in files.items()}
    sha = hashlib.sha256(local(ZIP).read_bytes()).hexdigest()

    def locales(archive):
        with ZipFile(archive) as package:
            return {name.split("/")[1].replace("_", "-") for name in package.namelist()
                    if re.fullmatch(r"_locales/[^/]+/messages.json", name)}

    public = locales(local(f"/download/proxyfox-v{PUBLIC}.zip"))
    require(locales(local(ZIP)) == set(LANGS), ZIP, "extension locale set")
    for r in paths:
        for l in LANGS:
            check_page(pages, l, r, sha, public)
    check_reader(pages)
    check_sitemap()
    if args.since:
        check_diff(args.since, paths)
    if ERRORS:
        raise SystemExit("\n".join(ERRORS))
    counts = Counter(tag for page in pages.values() for tag, _, _ in page.links())
    print(f"OK: {len(LANGS)} languages, {len(ROUTES)*len(LANGS)} canonical pages, "
          f"{len(LANGS)} error pages, {len(READER)} Reader notices, {sum(counts.values())} site references, sitemap and JSON-LD")


if __name__ == "__main__":
    main()
