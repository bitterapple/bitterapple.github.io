#!/usr/bin/env python3
"""Check product pages without installing dependencies or downloading binaries.

Default: source and translation consistency. --built: scan _site HTML.
--live: scan the published catalog (HTML only).
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

import full_i18n

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://bitterapple.github.io"
load = full_i18n.load


def fields(path):
    front = path.read_text().split("---", 2)[1]
    return {k: v.strip().strip('"').strip("'") for k, v in
            re.findall(r"^(\w+):\s*(.+)$", front, flags=re.M)}


def compact(value):
    return " ".join(value.split())


class Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.anchors = []
        self.links = []
        self.images = []
        self.sections = []
        self.active = []
        self.heading = None
        self.header = False
        self.header_text = []
        self.history_text = []
        self.compat_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        if tag == "a":
            href = attrs.get("href", "")
            self.links.append(href)
            if href.startswith("#") and len(href) > 1:
                self.anchors.append(href[1:])
        if tag == "header":
            self.header = True
        if tag == "section":
            self.active.append({"id": attrs.get("id"), "head": "", "body": [], "images": 0, "media": 0})
        if tag in ("h1", "h2", "h3", "h4"):
            self.heading = tag
            self.heading_text = []
        if tag == "img":
            self.images.append(attrs.get("src", ""))
            for section in self.active:
                section["images"] += 1
        if tag in ("video", "iframe", "audio"):
            for section in self.active:
                section["media"] += 1

    def handle_data(self, value):
        if self.header:
            self.header_text.append(value)
        for section in self.active:
            if section["id"] == "release-history":
                self.history_text.append(value)
            elif section["id"] == "compatibility":
                self.compat_text.append(value)
        if self.heading:
            self.heading_text.append(value)
        else:
            for section in self.active:
                section["body"].append(value)

    def handle_endtag(self, tag):
        if tag == "header":
            self.header = False
        if tag == self.heading:
            if self.active and not self.active[-1]["head"]:
                self.active[-1]["head"] = compact("".join(self.heading_text))
            self.heading = None
        if tag == "section" and self.active:
            self.sections.append(self.active.pop())

    def problems(self):
        errors = []
        for section in self.sections:
            if (section["head"] and not compact("".join(section["body"]))
                    and not section["images"] and not section["media"]):
                errors.append("empty section: " + section["head"])
        errors.extend("duplicate ID: " + key for key, n in Counter(self.ids).items() if n > 1)
        errors.extend("missing anchor: " + key for key in self.anchors if key not in self.ids)
        return errors


def source_check(support, releases, languages):
    errors = []
    snapshots = load(ROOT / "_data/i18n.json")["source"]
    catalogue = load(ROOT / "products.json")["products"]
    localized = {"/", "/support/privacy/"} | {row["path"] for row in support.values()}
    for slug, route in support.items():
        src = ROOT / route["path"].lstrip("/") / "index.html"
        raw = src.read_bytes()
        doc = load(ROOT / "_data/i18n_full" / (slug + ".json"))
        units, template = full_i18n.extract(raw.decode(), route["path"], localized)
        assert doc["source_units"] == units, f"{slug}: stale source units"
        assert (ROOT / "_includes/i18n_full" / (slug + ".html")).read_text() == template, f"{slug}: stale template"
        assert doc["source_blob"] == full_i18n.git_blob(raw), f"{slug}: stale source hash"
        if slug not in releases:
            continue
        release = releases[slug]
        raw_text = raw.decode()
        for name in ("header", "compatibility", "entry"):
            include = '{% include plugin-release-' + name + '.html slug="' + slug + '" %}'
            if raw_text.count(include) != 1 or template.count(include) != 1:
                errors.append(slug + ": missing/duplicate shared " + name)
        if not raw_text.index("plugin-release-header") < raw_text.index("plugin-release-compatibility") < raw_text.index("plugin-release-entry"):
            errors.append(slug + ": inconsistent section order")
        # Prevent obsolete standalone compatibility or screenshot sections from
        # returning after a showcase was moved to the shared header.
        if re.search(r"<h2[^>]*>\s*(?:Screenshots?|Requirements|System requirements|Install|Availability)\s*</h2>", raw_text, re.I):
            errors.append(slug + ": obsolete standalone section")
        if len(release["images"]) != 1:
            errors.append(slug + ": expected one showcase image")
        for image in release["images"]:
            if not (ROOT / image.lstrip("/")).is_file():
                errors.append(slug + ": missing showcase asset " + image)
        record = next((v for k, v in catalogue.items() if k.lower() == slug), None)
        if not record or record["latest_version"] != release["version"]:
            errors.append(slug + ": update feed version mismatch")
        for field, package in (("mac_route", "PKG"), ("win_route", "ZIP")):
            meta = fields(ROOT / release[field].lstrip("/") / "index.html")
            platform_version = release.get("win_version", release["version"]) if field == "win_route" else release["version"]
            if meta.get("download_version") != platform_version or meta.get("download_package") != package:
                errors.append(slug + ": download metadata mismatch " + field)
            if not meta.get("download_format") or not meta.get("download_target"):
                errors.append(slug + ": missing download target/format " + field)
            for version in re.findall(r"\b\d+\.\d+\.\d+\b", meta.get("description", "")):
                if version != platform_version:
                    errors.append(slug + ": stale download description " + field)
    print(f"Source: {len(support)} products; {len(releases)} shared plug-in layouts")
    return errors


def rendered_check(support, releases, languages, live):
    routes = [(slug, lang["code"], lang["prefix"] + route["path"])
              for slug, route in support.items() for lang in languages]

    def check(item):
        slug, lang, route = item
        try:
            if live:
                request = Request(BASE + route, headers={"User-Agent": "Product documentation consistency check"})
                with urlopen(request, timeout=15) as response:
                    html = response.read().decode()
            else:
                html = (ROOT / "_site" / route.lstrip("/") / "index.html").read_text()
            scan = Scan()
            scan.feed(html)
            errors = scan.problems()
            if slug in releases:
                release = releases[slug]
                expected = release["version"]
                if expected not in compact("".join(scan.header_text)):
                    errors.append("header missing current version " + expected)
                if "v" + expected not in compact("".join(scan.history_text)):
                    errors.append("history missing current release")
                if scan.ids.count("compatibility") != 1:
                    errors.append("missing or duplicate compatibility section")
                for field in ("mac_route", "win_route"):
                    meta = fields(ROOT / release[field].lstrip("/") / "index.html")
                    if meta["download_os"] not in compact("".join(scan.compat_text)) or meta["download_format"] not in compact("".join(scan.compat_text)):
                        errors.append("compatibility missing " + field)
                    if not any(url.split("?")[0] == release[field] for url in scan.links):
                        errors.append("missing download link " + field)
                for image in release["images"]:
                    if scan.images.count(image) != 1:
                        errors.append("showcase missing or duplicated")
            return [route + ": " + error for error in errors]
        except Exception as error:
            return [route + ": " + str(error)]
    with ThreadPoolExecutor(max_workers=10 if live else 4) as pool:
        errors = [error for group in pool.map(check, routes) for error in group]
    print(f"{'Published' if live else 'Built'} HTML: {len(routes)} pages checked")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--built", action="store_true")
    group.add_argument("--live", action="store_true")
    args = parser.parse_args()
    support = load(ROOT / "_data/i18n_support.json")["products"]
    data = load(ROOT / "_data/plugin_releases.json")
    releases = data["releases"]
    languages = load(ROOT / "_data/i18n.json")["languages"]
    errors = source_check(support, releases, languages)
    for lang in languages:
        code = lang["code"]
        if len(data["compatibility_ui"].get(code, [])) != 4:
            errors.append("missing compatibility translation: " + code)
    if args.built or args.live:
        errors += rendered_check(support, releases, languages, args.live)
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        sys.exit(1)
    print("PASS: product page consistency")


if __name__ == "__main__":
    main()
