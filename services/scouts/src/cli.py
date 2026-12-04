from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from shared.schemas.cards import IdeaCard

from .client import ToolLayerClient
from .connectors import GitHubScout, HackerNewsScout, YCDirectoryScout


async def run_scouts(
    *,
    source: str,
    limit: int,
    tool_layer_url: str | None = None,
) -> list[IdeaCard]:
    client = ToolLayerClient(base_url=tool_layer_url)
    cards: list[IdeaCard] = []
    if source in ("hn", "hackernews", "all"):
        cards.extend(await HackerNewsScout(client).collect(limit=limit))
    if source in ("github", "all"):
        cards.extend(await GitHubScout(client).collect(limit=limit))
    if source in ("yc", "all"):
        cards.extend(await YCDirectoryScout(client).collect(limit=limit))
    return cards


def main() -> None:
    parser = argparse.ArgumentParser(description="M4 Scout CronJob runner")
    parser.add_argument(
        "--source",
        default="all",
        choices=["hn", "hackernews", "github", "yc", "all"],
    )
    parser.add_argument("--limit", type=int, default=550)
    parser.add_argument("--output", type=Path, default=Path("data/scout_cards.jsonl"))
    args = parser.parse_args()

    cards = asyncio.run(run_scouts(source=args.source, limit=args.limit))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as fh:
        for card in cards:
            fh.write(card.model_dump_json() + "\n")
    print(f"Collected {len(cards)} cards -> {args.output}")


if __name__ == "__main__":
    main()
