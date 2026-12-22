"""Meko adapter: local engine + real Meko datapack via MCP connector helper.

Real path (verified 2026-12-22): the API key lives in Muse Secure Vault
(connection ``custom.meko``, Bearer). This module never sees the key; it
shells out to the custom-connector helper, which injects a surrogate that
Muse swaps for the real credential only on requests to mcp.mekodata.ai:

    python3 ~/workspace/custom-connectors/custom.meko/bin/client.py \
        call-tool --name <tool> --arguments-file <json>

Verified tools: conversation_create, datapack_list, datapack_create,
memory_add, memory_search, context_search. Note: memory_add lands in the
account's default datapack; context_search is datapack-scoped.
Datapack: contextcon-hackathon-yx (64e3ea5c-730f-4598-bed9-a5a99c24c574).
The earlier contextcon-hackathon datapack belongs to a different Meko
account and is not accessible with this key (datapack_access_denied).
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from .core import SharedDesk

HELPER = Path(os.environ.get(
    "MEKO_HELPER",
    Path.home() / "workspace/custom-connectors/custom.meko/bin/client.py"))
DEFAULT_DATAPACK_ID = "64e3ea5c-730f-4598-bed9-a5a99c24c574"  # contextcon-hackathon-yx


class MekoMcpClient:
    """Calls the real Meko MCP server through the connector helper."""

    backend = "meko-mcp (real datapack)"

    def __init__(self, datapack_id: str | None = None, helper: Path = HELPER):
        self.datapack_id = datapack_id or os.environ.get(
            "MEKO_DATAPACK_ID", DEFAULT_DATAPACK_ID)
        self.helper = Path(helper)
        self._conversation_id: str | None = None

    def call_tool(self, name: str, arguments: dict) -> dict:
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False) as fh:
            json.dump(arguments, fh)
            args_file = fh.name
        try:
            proc = subprocess.run(
                ["python3", str(self.helper), "call-tool",
                 "--name", name, "--arguments-file", args_file],
                capture_output=True, text=True, timeout=90)
        finally:
            os.unlink(args_file)
        if proc.returncode != 0:
            raise RuntimeError(f"Meko tool {name} failed: {proc.stderr.strip()}")
        result = json.loads(proc.stdout)
        if result.get("isError"):
            raise RuntimeError(f"Meko tool {name} returned isError")
        text = result["content"][0]["text"]
        return json.loads(text)

    @property
    def conversation_id(self) -> str:
        if not self._conversation_id:
            self._conversation_id = self.call_tool("conversation_create", {})["id"]
        return self._conversation_id

    def list_datapacks(self) -> list:
        return self.call_tool(
            "datapack_list", {"conversation_id": self.conversation_id})

    def add_memory(self, text: str, agent_id: str = "shareddesk:contextcon") -> dict:
        return self.call_tool("memory_add", {
            "text": text, "conversation_id": self.conversation_id,
            "agent_id": agent_id})

    def search_memory(self, query: str,
                      agent_id: str = "shareddesk:contextcon") -> dict:
        return self.call_tool("memory_search", {
            "query": query, "conversation_id": self.conversation_id,
            "agent_id": agent_id})

    def context_search(self, query: str) -> dict:
        return self.call_tool("context_search", {
            "query": query, "conversation_id": self.conversation_id,
            "datapack_id": self.datapack_id})


def connect(db_path: str = ":memory:", prefer_meko: bool = False):
    """Return (engine, backend_name).

    Local SharedDesk engine by default (deterministic demo/tests).
    With prefer_meko=True (or MEKO_DATAPACK_ID set) returns the real
    Meko MCP client; backend always reports which engine actually serves.
    """
    if prefer_meko or os.environ.get("MEKO_DATAPACK_ID"):
        if HELPER.exists():
            return MekoMcpClient(), MekoMcpClient.backend
    return SharedDesk(db_path), "local-sqlite (Meko swap-in ready)"
