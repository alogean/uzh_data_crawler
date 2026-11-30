from pathlib import Path

from uzh_crawler.store.cache_sqlite import StageCache

SOURCE = "https://www.phil.uzh.ch/"


def test_summary_and_tags_are_reused_only_for_the_same_markdown_model_language_and_file(tmp_path: Path):
    summary = tmp_path / "summaries" / "abc.md"
    summary.parent.mkdir(parents=True)
    summary.write_text("résumé\n", encoding="utf-8")
    hit = dict(source=SOURCE, content_hash="sha256:abc", model="claude-haiku-5-5", lang="fr", run_dir=tmp_path)
    with StageCache(tmp_path / "cache.sqlite") as cache:
        assert cache.semantics_reusable(**hit) is False
        cache.put_semantics(
            source=SOURCE,
            content_hash="sha256:abc",
            model="claude-haiku-5-5",
            lang="fr",
            output_file="summaries/abc.md",
            summary_hash="sha256:s",
        )
        assert cache.semantics_reusable(**hit) is True
        assert cache.semantics_reusable(**dict(hit, model="other-model")) is False
        assert cache.semantics_reusable(**dict(hit, content_hash="sha256:other")) is False
        assert cache.semantics_reusable(**dict(hit, lang="de")) is False
        summary.unlink()
        assert cache.semantics_reusable(**hit) is False
