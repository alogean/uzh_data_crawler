from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

USER_AGENT = "askUZH-TaxonomyCrawler/0.1 (+local; research)"
SUMMARY_LANGUAGES = ("fr", "de", "en")
# How the model, the efforts and the number of calls were chosen: docs/semanticer-performance.md.
SEMANTIC_MODEL = "claude-haiku-5-5"
READ_EFFORT = "low"  # one document: its summary and its tags
GROW_EFFORT = "medium"  # the taxonomy of the run
SEMANTIC_CONCURRENCY = 16
# The FAQ question is a yes or no; how the model was chosen is in docs/faq.md.
FAQ_MODEL = "qwen3.5:9b"
FAQ_CONCURRENCY = 4

# The keys of the manifest config that each command owns. A command rewrites
# only its own keys, so a later `semanticer` cannot change the recorded scope.
SCOPE_KEYS = (
    "seeds",
    "allow_subdomains",
    "include_prefixes",
    "exclude_path_contains",
    "discover_sitemaps",
)
CONFIG_KEYS = {
    "crawl": SCOPE_KEYS
    + ("max_pages", "max_depth", "sitemap_only", "rate_limit", "burst", "crawl_concurrency", "ignore_robots"),
    "scrape": ("rate_limit", "burst", "crawl_concurrency", "ignore_robots", "js_fallback"),
    "semanticer": ("semantic_model", "lang", "llm_concurrency"),
}
CONFIG_KEYS["run"] = tuple(
    dict.fromkeys(key for mode in ("crawl", "scrape", "semanticer") for key in CONFIG_KEYS[mode])
)


class ConfigError(ValueError):
    """The command cannot start (paths, seed, taxonomy, or Ollama)."""


@dataclass
class RunConfig:
    out_dir: Path
    seed_url: str = ""
    seed_urls: tuple[str, ...] = ()
    semantic_model: str = SEMANTIC_MODEL
    max_pages: int | None = 500
    max_depth: int | None = None
    allow_subdomains: bool = False
    crawl_concurrency: int = 20
    extract_workers: int | None = None
    llm_concurrency: int = SEMANTIC_CONCURRENCY
    lang: str = "fr"
    rate_limit: float = 3.0
    burst: int = 20
    ignore_robots: bool = False
    js_fallback: bool = False
    include_prefixes: dict[str, tuple[str, ...]] | None = None
    exclude_path_contains: tuple[str, ...] = ()
    discover_sitemaps: bool = True
    sitemap_only: bool = False
    refresh: bool = False
    tags_only: bool = False  # leave infered_taxonomy.json as it is
    rebuild: bool = False  # forget infered_taxonomy.json and make it again from the tags

    def __post_init__(self) -> None:
        if self.include_prefixes is None:
            self.include_prefixes = {}
        if not self.seed_urls and self.seed_url:
            self.seed_urls = (self.seed_url,)
        elif self.seed_urls and not self.seed_url:
            self.seed_url = self.seed_urls[0]

    def manifest_config(self) -> dict:
        return {
            "seeds": list(self.seed_urls),
            "allow_subdomains": self.allow_subdomains,
            "include_prefixes": {
                host: list(prefixes)
                for host, prefixes in sorted((self.include_prefixes or {}).items())
            },
            "exclude_path_contains": list(self.exclude_path_contains),
            "discover_sitemaps": self.discover_sitemaps,
            "sitemap_only": self.sitemap_only,
            "max_pages": self.max_pages,
            "max_depth": self.max_depth,
            "rate_limit": self.rate_limit,
            "burst": self.burst,
            "crawl_concurrency": self.crawl_concurrency,
            "ignore_robots": self.ignore_robots,
            "js_fallback": self.js_fallback,
            "semantic_model": self.semantic_model,
            "lang": self.lang,
            "llm_concurrency": self.llm_concurrency,
        }

    def adopt_scope(self, stored: dict) -> None:
        """Take the scope a previous `crawl` recorded for this run directory."""
        seeds = stored.get("seeds")
        if isinstance(seeds, list) and seeds:
            self.seed_urls = tuple(str(seed) for seed in seeds)
            self.seed_url = self.seed_urls[0]
        self.allow_subdomains = bool(stored.get("allow_subdomains", False))
        prefixes = stored.get("include_prefixes") or {}
        self.include_prefixes = {host: tuple(values) for host, values in prefixes.items()}
        self.exclude_path_contains = tuple(stored.get("exclude_path_contains") or ())
        self.discover_sitemaps = bool(stored.get("discover_sitemaps", False))
