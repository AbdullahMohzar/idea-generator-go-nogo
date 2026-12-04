from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime
from urllib.parse import quote_plus

from shared.schemas.cards import IdeaCard

from .client import ToolLayerClient

_TAG_RE = re.compile(r"<[^>]+>")


def make_card_id(source: str, canonical_key: str) -> str:
    digest = hashlib.sha256(f"{source}:{canonical_key}".encode()).hexdigest()[:12]
    return f"card_{digest}"


def _clean_html(text: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", text)).strip()


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _infer_niche_tags(text: str, extra: list[str] | None = None) -> list[str]:
    lower = text.lower()
    tags: list[str] = list(extra or [])
    keyword_map = {
        "devtools": ("cli", "sdk", "api", "developer", "git", "ci/cd", "lint", "debug", "docker"),
        "ai-agents": ("agent", "llm", "rag", "prompt", "embedding", "copilot", "mcp"),
        "saas": ("saas", "b2b", "workflow", "crm", "dashboard", "subscription", "billing"),
        "fintech": ("payment", "invoice", "fintech", "accounting", "tax", "banking", "ledger"),
        "edtech": ("student", "course", "university", "study", "tutor", "learning", "quiz"),
        "healthtech": ("clinic", "patient", "medical", "health", "hospital", "ehr", "hipaa"),
        "security": ("security", "auth", "vulnerability", "scanner", "policy", "rbac", "cve"),
        "data-infra": ("postgres", "sql", "etl", "pipeline", "analytics", "warehouse", "vector"),
    }
    for tag, words in keyword_map.items():
        if any(w in lower for w in words) and tag not in tags:
            tags.append(tag)
    return tags or ["general-tech"]


class HackerNewsScout:
    source_name = "hackernews"

    def __init__(self, tool_client: ToolLayerClient) -> None:
        self._client = tool_client

    async def collect(self, *, limit: int = 550) -> list[IdeaCard]:
        queries = [
            "tags=show_hn&hitsPerPage=100",
            "tags=ask_hn&query=pain+OR+frustrating+OR+need+a+tool&hitsPerPage=100",
            "tags=show_hn&query=open+source+OR+cli+OR+saas&hitsPerPage=100",
            "tags=story&query=Launch+HN&hitsPerPage=100",
        ]
        cards: list[IdeaCard] = []
        seen_ids: set[str] = set()
        now = datetime.now(UTC)

        for q in queries:
            if len(cards) >= limit:
                break
            for page in range(0, 3):
                if len(cards) >= limit:
                    break
                url = f"https://hn.algolia.com/api/v1/search_by_date?{q}&page={page}"
                raw = await self._client.fetch_json(url=url, source=self.source_name)
                if not isinstance(raw, dict):
                    continue
                hits = raw.get("hits") or []
                if not hits:
                    break
                for hit in hits:
                    if not isinstance(hit, dict):
                        continue
                    oid = str(hit.get("objectID") or "")
                    title = str(hit.get("title") or "").strip()
                    if not oid or not title:
                        continue
                    target_url = str(
                        hit.get("url") or f"https://news.ycombinator.com/item?id={oid}"
                    )
                    story_text = _clean_html(str(hit.get("story_text") or ""))
                    clean_title = re.sub(r"^(Show HN|Ask HN|Launch HN):\s*", "", title).strip()
                    full_text = f"{title}. {story_text}".strip()
                    cid = make_card_id(self.source_name, f"hn:{oid}")
                    if cid in seen_ids:
                        continue
                    seen_ids.add(cid)
                    cards.append(
                        IdeaCard(
                            id=cid,
                            name=clean_title[:240],
                            summary=clean_title[:400],
                            problem=story_text[:600] if "Ask HN" in title else "",
                            customer="developers / tech early adopters",
                            niche_tags=_infer_niche_tags(full_text),
                            stage=(
                                "launched"
                                if "Show HN" in title or "Launch HN" in title
                                else "idea"
                            ),
                            funding_usd=None,
                            source=self.source_name,
                            url=target_url,
                            published_at=_parse_date(hit.get("created_at")),
                            fetched_at=now,
                            text=full_text,
                        )
                    )
                    if len(cards) >= limit:
                        break
        return cards


class GitHubScout:
    source_name = "github"

    def __init__(self, tool_client: ToolLayerClient) -> None:
        self._client = tool_client

    async def collect(self, *, limit: int = 550) -> list[IdeaCard]:
        queries = [
            "topic:developer-tools stars:>50",
            "topic:ai-agents stars:>50",
            "topic:rag stars:>30",
            "topic:saas stars:>30",
            "topic:cli stars:>100",
            "topic:kubernetes stars:>50",
            "topic:devops stars:>50",
        ]
        cards: list[IdeaCard] = []
        seen_ids: set[str] = set()
        now = datetime.now(UTC)

        for q in queries:
            if len(cards) >= limit:
                break
            url = (
                "https://api.github.com/search/repositories"
                f"?q={quote_plus(q)}&sort=stars&order=desc&per_page=100"
            )
            raw = await self._client.fetch_json(url=url, source=self.source_name)
            if not isinstance(raw, dict):
                continue
            items = raw.get("items") or []
            for repo in items:
                if not isinstance(repo, dict):
                    continue
                full_name = str(repo.get("full_name") or "").strip()
                html_url = str(repo.get("html_url") or "").strip()
                if not full_name or not html_url:
                    continue
                desc = str(repo.get("description") or "").strip()
                topics = [str(t) for t in (repo.get("topics") or [])[:5]]
                stars = int(repo.get("stargazers_count") or 0)
                lang = str(repo.get("language") or "unknown")
                full_text = (
                    f"{full_name}: {desc}. Language: {lang}. Stars: {stars}. "
                    f"Topics: {', '.join(topics)}"
                ).strip()
                cid = make_card_id(self.source_name, html_url.lower())
                if cid in seen_ids:
                    continue
                seen_ids.add(cid)
                cards.append(
                    IdeaCard(
                        id=cid,
                        name=str(repo.get("name") or full_name)[:240],
                        summary=(desc or full_name)[:400],
                        problem="",
                        customer="software engineers",
                        niche_tags=_infer_niche_tags(full_text, extra=topics[:3]),
                        stage="launched",
                        funding_usd=None,
                        source=self.source_name,
                        url=html_url,
                        published_at=_parse_date(repo.get("created_at")),
                        fetched_at=now,
                        text=full_text,
                    )
                )
                if len(cards) >= limit:
                    break
        return cards


class YCDirectoryScout:
    source_name = "yc"

    def __init__(self, tool_client: ToolLayerClient) -> None:
        self._client = tool_client

    async def collect(self, *, limit: int = 600) -> list[IdeaCard]:
        url = "https://yc-oss.github.io/api/companies/all.json"
        raw = await self._client.fetch_json(url=url, source=self.source_name)
        if not isinstance(raw, list):
            return []

        now = datetime.now(UTC)
        cards: list[IdeaCard] = []
        # Prefer recent batches first
        ordered = sorted(
            [r for r in raw if isinstance(r, dict)],
            key=lambda r: int(r.get("launched_at") or 0),
            reverse=True,
        )
        for comp in ordered:
            name = str(comp.get("name") or "").strip()
            one_liner = str(comp.get("one_liner") or "").strip()
            long_desc = str(comp.get("long_description") or "").strip()
            slug = str(comp.get("slug") or name.lower().replace(" ", "-"))
            comp_url = str(
                comp.get("url") or f"https://www.ycombinator.com/companies/{slug}"
            )
            if not name or not (one_liner or long_desc):
                continue

            tags_raw = [str(t).lower().replace(" ", "-") for t in (comp.get("tags") or [])[:4]]
            industry = str(comp.get("industry") or "").lower().replace(" ", "-")
            extra_tags = [t for t in [*tags_raw, industry] if t]
            batch = str(comp.get("batch") or "")
            stage_raw = str(comp.get("stage") or "unknown").lower()
            launched_ts = comp.get("launched_at")
            pub_date: date | None = None
            if isinstance(launched_ts, int | float) and launched_ts > 0:
                pub_date = datetime.fromtimestamp(launched_ts, tz=UTC).date()

            full_text = f"{name} ({batch}): {one_liner}. {long_desc}".strip()
            cid = make_card_id(self.source_name, comp_url.lower())
            cards.append(
                IdeaCard(
                    id=cid,
                    name=name[:240],
                    summary=(one_liner or long_desc)[:400],
                    problem=long_desc[:600],
                    customer=str(comp.get("subindustry") or "B2B / startup customers"),
                    niche_tags=_infer_niche_tags(full_text, extra=extra_tags[:4]),
                    stage=stage_raw,
                    funding_usd=None,
                    source=self.source_name,
                    url=comp_url,
                    published_at=pub_date,
                    fetched_at=now,
                    text=full_text,
                )
            )
            if len(cards) >= limit:
                break
        return cards
