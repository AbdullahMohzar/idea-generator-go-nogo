"""M6i Snapshot Builder: collects >=1,500 live cards via M5 ToolLayerFetcher and saves snapshot."""

from __future__ import annotations

import asyncio
import importlib
from pathlib import Path

from services.kb.src.hybrid import HybridKnowledgeBase
from services.scouts.src.client import ToolLayerClient
from services.scouts.src.connectors import GitHubScout, HackerNewsScout, YCDirectoryScout

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = REPO_ROOT / "data" / "snapshot_cards.jsonl.gz"


async def build_live_snapshot(
    *,
    per_source_limit: int = 600,
    output_path: Path = SNAPSHOT_PATH,
) -> tuple[int, dict[str, int]]:
    tool_cfg_mod = importlib.import_module("services.tool-layer.src.config")
    tool_fetcher_mod = importlib.import_module("services.tool-layer.src.fetcher")

    cfg = tool_cfg_mod.load_allowlist_config(REPO_ROOT / "config" / "allowlist.yaml")
    fetcher = tool_fetcher_mod.ToolLayerFetcher(cfg)
    try:
        client = ToolLayerClient(direct_fetcher=fetcher)
        hn_cards = await HackerNewsScout(client).collect(limit=per_source_limit)
        print(f"Fetched HackerNews cards: {len(hn_cards)}")
        gh_cards = await GitHubScout(client).collect(limit=per_source_limit)
        print(f"Fetched GitHub cards: {len(gh_cards)}")
        yc_cards = await YCDirectoryScout(client).collect(limit=per_source_limit)
        print(f"Fetched YC Directory cards: {len(yc_cards)}")
    finally:
        await fetcher.close()

    kb = HybridKnowledgeBase()
    added, dropped = kb.ingest_cards([*hn_cards, *gh_cards, *yc_cards])
    cards = kb.all_cards()
    kb.save_snapshot(cards, output_path)
    stats = kb.stats()
    print(
        f"Snapshot saved to {output_path}: total={stats.total_cards} "
        f"(added={added}, dropped={dropped}), by_source={stats.cards_by_source}"
    )
    return stats.total_cards, stats.cards_by_source


def main() -> None:
    total, by_source = asyncio.run(build_live_snapshot())
    if total < 1500:
        raise SystemExit(f"Expected >=1500 deduplicated cards, got {total}")
    if len(by_source) < 3:
        raise SystemExit(f"Expected >=3 sources, got {by_source}")


if __name__ == "__main__":
    main()
