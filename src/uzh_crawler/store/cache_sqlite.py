from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from uzh_crawler.store.paths import safe_join

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS semantics (
      source TEXT PRIMARY KEY,
      content_hash TEXT NOT NULL,
      model TEXT NOT NULL,
      lang TEXT NOT NULL,
      output_file TEXT NOT NULL,
      summary_hash TEXT NOT NULL,
      updated_at INTEGER NOT NULL
    )
    """,
)


class StageCache:
    """Remembers what each model call was made from, so an identical call is skipped.

    The summary and the tags of a document depend on its Markdown, the model and
    the language.
    """

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._conn = sqlite3.connect(path)
        for statement in _SCHEMA:
            self._conn.execute(statement)
        self._conn.commit()

    def put_semantics(
        self,
        *,
        source: str,
        content_hash: str,
        model: str,
        lang: str,
        output_file: str,
        summary_hash: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO semantics
              (source, content_hash, model, lang, output_file, summary_hash, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (source, content_hash, model, lang, output_file, summary_hash, int(time.time())),
        )
        self._conn.commit()

    def semantics_reusable(
        self,
        *,
        source: str,
        content_hash: str,
        model: str,
        lang: str,
        run_dir: Path,
    ) -> bool:
        row = self._conn.execute(
            "SELECT content_hash, model, lang, output_file FROM semantics WHERE source = ?",
            (source,),
        ).fetchone()
        if row is None or (row[0], row[1], row[2]) != (content_hash, model, lang):
            return False
        return _exists(run_dir, row[3])

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> StageCache:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _exists(run_dir: Path, relative: str) -> bool:
    try:
        return safe_join(run_dir, relative).is_file()
    except ValueError:
        return False
