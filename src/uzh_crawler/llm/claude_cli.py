"""Claude models through the ``claude`` command, on the subscription of whoever is logged in.

Each call is one process without tools, settings, memory or session: the system
prompt, the document, the answer. ``ANTHROPIC_API_KEY`` is hidden from it, because
the command would otherwise bill that key instead of the subscription.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile

from uzh_crawler.config import ConfigError
from uzh_crawler.llm.errors import ModelOutputError

TIMEOUT = 180.0
_HIDDEN = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDECODE")


class ClaudeCliChat:
    def __init__(self, *, effort: str, command: str = "claude"):
        self.effort = effort
        self.command = command

    async def prepare(self) -> None:
        if shutil.which(self.command) is None:
            raise ConfigError("la commande claude est introuvable : installez Claude Code et connectez-vous")

    async def text(self, *, model: str, system: str, user: str) -> str:
        """One answer in free text. An answer cut at the length limit is refused."""
        with tempfile.TemporaryDirectory(prefix="uzh-claude-") as empty:
            process = await asyncio.create_subprocess_exec(
                self.command, "-p", "--model", model, "--effort", self.effort, "--system-prompt", system,
                "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
                "--output-format", "json",
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                env={name: value for name, value in os.environ.items() if name not in _HIDDEN}, cwd=empty,
            )
            try:
                out, err = await asyncio.wait_for(process.communicate(user.encode("utf-8")), TIMEOUT)
            except TimeoutError as exc:
                process.kill()
                await process.wait()
                raise ModelOutputError(f"claude did not answer in {TIMEOUT:.0f} s") from exc
        return self._answer(out, err, process.returncode)

    def _answer(self, out: bytes, err: bytes, code: int | None) -> str:
        try:
            body = json.loads(out)
        except json.JSONDecodeError as exc:
            detail = (err or out).decode("utf-8", "replace").strip()[-300:]
            raise ModelOutputError(f"claude failed (exit {code}): {detail}") from exc
        answer = str(body.get("result") or "")
        if body.get("is_error") and "limit" in answer.lower():
            # Every other call would fail too: stop here, the run resumes later.
            raise ConfigError(f"claude : {answer[:300]}")
        if body.get("is_error") or not answer.strip():
            raise ModelOutputError(f"claude refused: {answer[:300] or body.get('subtype')}")
        if body.get("stop_reason") == "max_tokens":
            raise ModelOutputError("model output was cut at the length limit")
        return answer
