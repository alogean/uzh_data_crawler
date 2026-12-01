from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from uzh_crawler.config import (
    FAQ_CONCURRENCY,
    FAQ_MODEL,
    SEMANTIC_CONCURRENCY,
    SEMANTIC_MODEL,
    SUMMARY_LANGUAGES,
    ConfigError,
    RunConfig,
)
from uzh_crawler.pipeline import execute
from uzh_crawler.scope import bare_host
from uzh_crawler.sections import study_section_scope
from uzh_crawler.taxonomy import TaxonomyError
from uzh_crawler.urls import host_of, is_uzh_host, normalize_url

CRAWLING = {"crawl", "run"}


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(1)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        if args.command == "validate":
            return _validate(args)
        if args.command == "taxonomy":
            from uzh_crawler.gate.commands import run

            return run(args)
        if args.command == "infered":
            from uzh_crawler.semanticer.edits import run as run_infered

            return run_infered(args)
        if args.command == "faq":
            return _faq(args)
        if args.command == "dashboard":
            return _dashboard(args)
        if args.command == "translate":
            from uzh_crawler.translate import run as run_translate

            return run_translate(args)
        config = _config_from_args(args)
        urls = tuple(getattr(args, "urls", None) or ())
        return asyncio.run(execute(config, mode=args.command, urls=urls))
    except (ConfigError, TaxonomyError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


def _parser() -> Parser:
    parser = Parser(
        prog="uzh_crawler",
        description=(
            "Trois étapes sur un répertoire de run : crawl (lister les URL), scrape (télécharger), "
            "semanticer (résumer, taguer et inférer la taxonomie du run)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)

    crawl = sub.add_parser("crawl", help="Liste toutes les URL d'un domaine ou d'une section")
    _add_target_args(crawl)
    _add_out(crawl)
    _add_scope_args(crawl)
    _add_http_args(crawl, max_pages=500)

    scrape = sub.add_parser("scrape", help="Télécharge les URL et en extrait le texte")
    scrape.add_argument("urls", nargs="*", metavar="URL", help="URL à télécharger (défaut : celles du run)")
    _add_out(scrape)
    _add_http_args(scrape, max_pages=0)
    _add_scrape_args(scrape)

    semanticer = sub.add_parser(
        "semanticer", help="Résume et tague les documents, puis en infère la taxonomie du run"
    )
    semanticer.add_argument("urls", nargs="*", metavar="URL", help="URL à relire (défaut : celles du run)")
    _add_out(semanticer)
    _add_llm_args(semanticer)

    run = sub.add_parser("run", help="Enchaîne crawl, scrape et semanticer")
    _add_target_args(run)
    _add_out(run)
    _add_scope_args(run)
    _add_http_args(run, max_pages=500)
    _add_scrape_args(run)
    _add_llm_args(run)

    faq = sub.add_parser("faq", help="Dit quelles pages téléchargées contiennent une FAQ")
    faq.add_argument("urls", nargs="*", metavar="URL", help="URL à rejuger (défaut : celles du run)")
    _add_out(faq)
    faq.add_argument("--model", default=FAQ_MODEL, help=f"Défaut : {FAQ_MODEL}")
    faq.add_argument("--ollama-url", default="http://localhost:11434")
    faq.add_argument("--llm-concurrency", type=int, default=FAQ_CONCURRENCY, help="Appels simultanés")

    validate = sub.add_parser("validate", help="Vérifie crawl.json, les résumés et infered_taxonomy.json")
    _add_out(validate)

    dashboard = sub.add_parser("dashboard", help="Prépare un run pour le tableau de bord de browser/")
    _add_out(dashboard)
    dashboard.add_argument("--dest", default="browser/run", help="Dossier écrit (défaut : browser/run)")
    dashboard.add_argument("--name", help="Nom du run affiché par la page (défaut : le nom du run)")
    dashboard.add_argument("--no-content", action="store_true", help="N'écrit pas le texte extrait des documents (pour publier la page)")

    translate = sub.add_parser("translate", help="Traduit titres, résumés, mots-clés et termes d'un run dans les autres langues")
    _add_out(translate)
    translate.add_argument("--langs", help="Langues cibles séparées par des virgules (défaut : les deux autres de fr, de, en)")
    translate.add_argument("--model", default=SEMANTIC_MODEL, help=f"Modèle Claude. Défaut : {SEMANTIC_MODEL}")
    translate.add_argument("--llm-concurrency", type=int, default=SEMANTIC_CONCURRENCY, help=f"Appels simultanés (défaut : {SEMANTIC_CONCURRENCY})")

    from uzh_crawler.semanticer.edits import add_parser as add_infered_parser

    add_infered_parser(sub, Parser)

    from uzh_crawler.gate.commands import add_parser

    add_parser(sub, Parser)
    return parser


def _dashboard(args: argparse.Namespace) -> int:
    from uzh_crawler.dashboard import build

    counts = build(Path(args.out), Path(args.dest), args.name, content=not args.no_content)
    print(
        f"dashboard: {counts['documents']} documents, {counts['sites']} sites, "
        f"{counts['nodes']} nodes -> {args.dest}"
    )
    return 0


def _add_out(command: argparse.ArgumentParser) -> None:
    command.add_argument("--out", required=True, help="Répertoire du run")
    command.add_argument("--verbose", action="store_true")


def _add_target_args(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "targets",
        nargs="*",
        metavar="DOMAINE",
        help="Domaine ou URL de départ sur uzh.ch, par exemple phil.uzh.ch",
    )
    command.add_argument(
        "--seed",
        action="append",
        help="URL de départ sur uzh.ch. Répéter l'option pour plusieurs pages.",
    )
    command.add_argument(
        "--study-sections",
        action="store_true",
        help=(
            "Ajoute les huit sections études et facultés "
            "(phil, oec, es, econ, df, ipz) et confine chacune à son dossier."
        ),
    )


def _add_scope_args(command: argparse.ArgumentParser) -> None:
    command.add_argument("--max-depth", type=int, default=None)
    scope = command.add_mutually_exclusive_group()
    scope.add_argument(
        "--allow-subdomains",
        action="store_true",
        help="Suivre les autres hôtes *.uzh.ch",
    )
    scope.add_argument(
        "--same-host",
        action="store_true",
        help="Rester sur l'hôte de départ (défaut)",
    )
    command.add_argument(
        "--include-prefix",
        nargs=2,
        action="append",
        default=[],
        metavar=("HOST", "PREFIX"),
        help=(
            "Confine un hôte à un préfixe de chemin. "
            "Le préfixe couvre le chemin exact et tout ce qui le suit. "
            "Répéter l'option ; lister l'index (.html) et le dossier à part."
        ),
    )
    command.add_argument(
        "--exclude-path",
        action="append",
        default=[],
        metavar="TOKEN",
        help="Ignore les URL dont le chemin contient ce texte. Répéter l'option.",
    )
    sitemap = command.add_mutually_exclusive_group()
    sitemap.add_argument(
        "--no-sitemap",
        action="store_true",
        help="Ne lit pas les sitemaps ; la liste vient des liens seulement.",
    )
    sitemap.add_argument(
        "--sitemap-only",
        action="store_true",
        help="Liste les URL des sitemaps sans lire aucune page. Le plus rapide.",
    )


def _add_http_args(command: argparse.ArgumentParser, *, max_pages: int) -> None:
    command.add_argument(
        "--max-pages",
        type=int,
        default=max_pages,
        help=f"Nombre maximum de requêtes de pages (0 = sans plafond, défaut {max_pages})",
    )
    command.add_argument(
        "--rate-limit",
        type=float,
        default=3.0,
        help="Requêtes par seconde et par hôte (0 = sans pause)",
    )
    command.add_argument(
        "--burst",
        type=int,
        default=20,
        help="Requêtes qu'un hôte reçoit d'un coup avant que le débit s'applique",
    )
    command.add_argument("--crawl-concurrency", type=int, default=20)
    command.add_argument("--ignore-robots", action="store_true")


def _add_scrape_args(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--refresh",
        action="store_true",
        help="Redemande aussi les pages déjà stockées (requête conditionnelle)",
    )
    command.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Processus de conversion en Markdown (défaut : jusqu'à 8 selon la machine ; 1 = aucun)",
    )
    command.add_argument(
        "--js-fallback",
        action="store_true",
        help="Un passage Playwright si le texte utile fait moins de 200 caractères",
    )


def _add_llm_args(command: argparse.ArgumentParser) -> None:
    command.add_argument("--model", default=SEMANTIC_MODEL, help=f"Modèle Claude. Défaut : {SEMANTIC_MODEL}")
    command.add_argument(
        "--llm-concurrency", type=int, default=SEMANTIC_CONCURRENCY,
        help=f"Appels simultanés (défaut : {SEMANTIC_CONCURRENCY})",
    )
    command.add_argument(
        "--tags-only", action="store_true", help="Résume et tague sans toucher à infered_taxonomy.json"
    )
    command.add_argument(
        "--rebuild", action="store_true", help="Refait infered_taxonomy.json à partir des tags, sans relire les documents"
    )
    command.add_argument("--lang", choices=SUMMARY_LANGUAGES, default="fr")


def _config_from_args(args: argparse.Namespace) -> RunConfig:
    out = Path(args.out)
    if out.exists() and not out.is_dir():
        raise ConfigError(f"--out is not a directory: {out}")
    max_pages = getattr(args, "max_pages", 0)
    if max_pages == 0:
        max_pages = None
    else:
        _check_minimum("--max-pages", max_pages, 1)
    _check_minimum("--crawl-concurrency", getattr(args, "crawl_concurrency", 1), 1)
    _check_minimum("--llm-concurrency", getattr(args, "llm_concurrency", 1), 1)
    _check_minimum("--rate-limit", getattr(args, "rate_limit", 0), 0)
    _check_minimum("--burst", getattr(args, "burst", 1), 1)
    max_depth = getattr(args, "max_depth", None)
    if max_depth is not None:
        _check_minimum("--max-depth", max_depth, 0)

    seeds: list[str] = []
    section_prefixes: dict[str, tuple[str, ...]] = {}
    if args.command in CRAWLING:
        if args.study_sections:
            section_seeds, section_prefixes = study_section_scope()
            seeds.extend(section_seeds)
        for raw in [*(args.targets or []), *(args.seed or [])]:
            seed = _seed_url(raw)
            if seed not in seeds:
                seeds.append(seed)
        if not seeds:
            raise ConfigError("a seed URL is required")
    prefixes = _merge_prefixes(
        section_prefixes,
        _include_prefixes(getattr(args, "include_prefix", []) or []),
    )
    excludes = tuple(
        token.strip()
        for token in (getattr(args, "exclude_path", []) or [])
        if token and token.strip()
    )
    return RunConfig(
        out_dir=out,
        seed_urls=tuple(seeds),
        semantic_model=getattr(args, "model", SEMANTIC_MODEL),
        max_pages=max_pages,
        max_depth=max_depth,
        allow_subdomains=bool(getattr(args, "allow_subdomains", False)),
        crawl_concurrency=getattr(args, "crawl_concurrency", 20),
        extract_workers=getattr(args, "workers", None),
        llm_concurrency=getattr(args, "llm_concurrency", SEMANTIC_CONCURRENCY),
        lang=getattr(args, "lang", "fr"),
        rate_limit=getattr(args, "rate_limit", 3.0),
        burst=getattr(args, "burst", 20),
        ignore_robots=bool(getattr(args, "ignore_robots", False)),
        js_fallback=bool(getattr(args, "js_fallback", False)),
        include_prefixes=prefixes,
        exclude_path_contains=excludes,
        discover_sitemaps=not getattr(args, "no_sitemap", False),
        sitemap_only=bool(getattr(args, "sitemap_only", False)),
        refresh=bool(getattr(args, "refresh", False)),
        rebuild=bool(getattr(args, "rebuild", False)),
        tags_only=bool(getattr(args, "tags_only", False)),
    )


def _seed_url(raw: str) -> str:
    """A start URL from ``phil.uzh.ch``, ``phil.uzh.ch/de/studium.html`` or a full URL."""
    text = raw.strip()
    if "://" not in text:
        text = f"https://{text}"
    try:
        seed = normalize_url(text)
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc
    if not is_uzh_host(host_of(seed)):
        raise ConfigError(f"seed host is outside uzh.ch: {seed}")
    return seed


def _merge_prefixes(
    base: dict[str, tuple[str, ...]],
    extra: dict[str, tuple[str, ...]],
) -> dict[str, tuple[str, ...]]:
    merged: dict[str, list[str]] = {host: list(prefixes) for host, prefixes in base.items()}
    for host, prefixes in extra.items():
        current = merged.setdefault(host, [])
        for prefix in prefixes:
            if prefix not in current:
                current.append(prefix)
    return {host: tuple(prefixes) for host, prefixes in merged.items()}


def _include_prefixes(pairs: list[list[str]]) -> dict[str, tuple[str, ...]]:
    grouped: dict[str, list[str]] = {}
    for host_raw, prefix_raw in pairs:
        host = bare_host(host_raw.strip())
        if not host or not is_uzh_host(host):
            raise ConfigError(f"--include-prefix host is outside uzh.ch: {host_raw}")
        prefix = prefix_raw.strip()
        if not prefix.startswith("/") or not prefix.strip("/ \t"):
            raise ConfigError(
                f"--include-prefix {prefix_raw!r} would match every URL on {host}"
            )
        if any(char in prefix for char in "?#\\"):
            raise ConfigError(f"--include-prefix must be a path, not {prefix_raw!r}")
        current = grouped.setdefault(host, [])
        if prefix not in current:
            current.append(prefix)
    return {host: tuple(prefixes) for host, prefixes in grouped.items()}


def _faq(args: argparse.Namespace) -> int:
    from uzh_crawler.faq.explorer import explore
    from uzh_crawler.pipeline import normalize_targets

    _check_minimum("--llm-concurrency", args.llm_concurrency, 1)
    report = asyncio.run(
        explore(
            Path(args.out),
            model=args.model,
            urls=normalize_targets(tuple(args.urls)),
            ollama_url=args.ollama_url,
            concurrency=args.llm_concurrency,
        )
    )
    return 2 if report["stats"]["errors"] else 0


def _validate(args: argparse.Namespace) -> int:
    from uzh_crawler.validate import validate_run

    errors = validate_run(Path(args.out))
    if not errors:
        print("validate: ok")
        return 0
    for error in errors:
        print(error, file=sys.stderr)
    return 2


def _check_minimum(flag: str, value: float, minimum: float) -> None:
    if value < minimum:
        raise ConfigError(f"{flag} must be >= {minimum}")
