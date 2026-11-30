"""Which unit a site belongs to, read in the pages themselves.

The title of every page of the UZH ends with the unit of its site:
"Teaching Center | Department of Finance | UZH". A PDF has no such title, so it
takes the name that is most frequent among the pages of its host.

Without it the model guesses the unit from the address, and guesses wrong: it
read "df.uzh.ch" as a faculty of law (droit).
"""

from __future__ import annotations

import html
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from uzh_crawler.store.crawl_json import CrawlManifest
from uzh_crawler.store.paths import safe_join

_TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.DOTALL | re.IGNORECASE)
# The title stands at the top of the file; the rest is not read.
_HEAD = 32_768


def site_of_title(title: str) -> str | None:
    """"Teaching Center | Department of Finance | UZH" gives "Department of Finance"."""
    parts = [" ".join(part.split()) for part in html.unescape(title).split("|")]
    if len(parts) < 3 or parts[-1] != "UZH" or not parts[-2]:
        return None
    return parts[-2]


def site_names(run_dir: Path, manifest: CrawlManifest) -> dict[str, str]:
    """For each URL of the run, the name of its site. A URL whose site is unknown is left out."""
    own: dict[str, str] = {}
    of_host: dict[str, Counter] = defaultdict(Counter)
    for page in manifest.pages:
        if not (page.file_path or "").endswith(".html"):
            continue
        try:
            with safe_join(run_dir, page.file_path).open("rb") as file:
                match = _TITLE.search(file.read(_HEAD))
        except (OSError, ValueError):
            continue
        name = site_of_title(match.group(1).decode("utf-8", "replace")) if match else None
        if name:
            own[page.normalized_url] = name
            of_host[_host(page.normalized_url)][name] += 1
    usual = {host: names.most_common(1)[0][0] for host, names in of_host.items()}
    names = {}
    for page in manifest.pages:
        name = own.get(page.normalized_url) or usual.get(_host(page.normalized_url))
        if name:
            names[page.normalized_url] = name
    return names


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")
