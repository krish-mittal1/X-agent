"""Outbound Engagement & Infiltration Engine for @ssh_bugs.

Allows the agent to act like a real person on X:
1. Scan top viral handles across all Indian niches (fights/kalesh, cricket, memes, politics, finance).
2. Generate 5 distinct banger response options:
   - Sarcastic: witty, ironic, sharp reality-check.
   - Strong Take: opinionated, viral debate trigger.
   - Bakchodi: desi group-chat humor, everyday relatable observation.
   - Quote-Tweet: above-the-fold hook for an independent take on our feed.
   - Value-Add: missing metrics, hidden catch, consumer/wallet impact.
3. Publish via Brave CDP browser automation (reply, quote-tweet, or retweet).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.logging_config import get_logger
from app.memory.models import DRAFT_APPROVED, DRAFT_NEEDS_REVIEW, Draft
from app.memory.repositories import DraftRepository
from app.providers.base import LLMMessage
from app.providers.factory import LLMService
from app.publishing.brave_cdp import BraveCDPPublisher
from app.schemas.publishing import PublishResult

logger = get_logger(__name__)


def rotate_handle_batch(
    handles: list[str], *, batch_size: int, rotation_index: int
) -> list[str]:
    """Return a deterministic rotating slice so each configured author is scanned."""
    clean = [handle.strip().lstrip("@") for handle in handles if handle.strip().lstrip("@")]
    if not clean:
        return []
    count = max(1, min(len(clean), int(batch_size)))
    start = (max(0, int(rotation_index)) * count) % len(clean)
    return [clean[(start + offset) % len(clean)] for offset in range(count)]


def rank_viral_candidates(
    candidates: list[dict[str, Any]],
    minimum_impressions: int,
    *,
    allow_below_threshold: bool = True,
) -> list[dict[str, Any]]:
    """Keep candidates with observed public reach and rank strongest first."""
    valid = [
        candidate
        for candidate in candidates
        if candidate.get("tweet_id") and candidate.get("text")
    ]
    eligible = [
        candidate
        for candidate in valid
        if int(candidate.get("impressions") or 0) >= minimum_impressions
    ]
    # Autonomous callers opt out of the historical fallback. A missing metric
    # is not evidence of reach and must never be treated as viral.
    pool = eligible if eligible or not allow_below_threshold else valid
    return sorted(
        pool,
        key=lambda candidate: (
            int(candidate.get("impressions") or 0),
            int(candidate.get("likes") or 0),
            int(candidate.get("replies") or 0),
        ),
        reverse=True,
    )


def rank_timely_candidates(
    candidates: list[dict[str, Any]], *, now: datetime, max_age_hours: int
) -> list[dict[str, Any]]:
    """Prefer observed reach per hour; X snowflake IDs supply creation time."""
    ranked = []
    for candidate in candidates:
        try:
            created = ((int(candidate["tweet_id"]) >> 22) + 1288834974657) / 1000
            age = (now.timestamp() - created) / 3600
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not 0 <= age <= max_age_hours:
            continue
        score = int(candidate.get("impressions") or 0) / max(1.0, age)
        ranked.append((score, candidate))
    return [candidate for _, candidate in sorted(ranked, key=lambda row: row[0], reverse=True)]


def score_opportunity(candidate: dict[str, Any], *, account_followers: int = 0) -> float:
    """Score a conversation for human review without applying a viral cutoff.

    Inputs are deliberately optional and missing observations contribute zero;
    the score is a ranking aid, never evidence that a post should be published.
    """
    impressions = max(0, int(candidate.get("impressions") or 0))
    likes = max(0, int(candidate.get("likes") or 0))
    replies = max(0, int(candidate.get("replies") or 0))
    reposts = max(0, int(candidate.get("reposts") or 0))
    engagement = likes + (2 * replies) + reposts
    engagement_rate = min(1.0, engagement / max(1, impressions))
    reach_relative = min(1.0, impressions / max(1, account_followers * 25)) if account_followers else 0.0
    freshness = max(0.0, min(1.0, float(candidate.get("freshness") or candidate.get("freshness_score") or 0.0)))
    relevance = max(0.0, min(1.0, float(candidate.get("relevance") or candidate.get("relevance_score") or 0.0)))
    conversation = max(0.0, min(1.0, float(candidate.get("conversation_quality") or 0.0)))
    overlap = max(0.0, min(1.0, float(candidate.get("audience_overlap") or 0.0)))
    contribution = max(0.0, min(1.0, float(candidate.get("commentary_opportunity") or 0.0)))
    return round(
        0.22 * freshness
        + 0.22 * relevance
        + 0.18 * conversation
        + 0.14 * overlap
        + 0.14 * contribution
        + 0.06 * engagement_rate
        + 0.04 * reach_relative,
        4,
    )


def rank_opportunities(
    candidates: list[dict[str, Any]], *, account_followers: int = 0
) -> list[dict[str, Any]]:
    """Return review-only opportunities ranked by explainable composite score."""
    ranked: list[dict[str, Any]] = []
    for candidate in candidates:
        if not candidate.get("tweet_id") or not candidate.get("text"):
            continue
        scored = dict(candidate)
        scored["opportunity_score"] = score_opportunity(
            scored, account_followers=account_followers
        )
        ranked.append(scored)
    return sorted(ranked, key=lambda item: item["opportunity_score"], reverse=True)


@dataclass(frozen=True)
class BangerProposal:
    target_post_url: str
    target_post_id: str
    target_author: str
    target_text: str
    sarcastic: str
    value_add: str
    quote_tweet: str
    rage_bait: str = ""
    bakchodi: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_post_url": self.target_post_url,
            "target_post_id": self.target_post_id,
            "target_author": self.target_author,
            "target_text": self.target_text,
            "sarcastic": self.sarcastic,
            "value_add": self.value_add,
            "quote_tweet": self.quote_tweet,
            "rage_bait": self.rage_bait,
            "bakchodi": self.bakchodi,
        }


def extract_tweet_metadata(tweet_url: str) -> tuple[str, str]:
    """Extract (author_handle, tweet_id) from an X/Twitter status URL."""
    clean = tweet_url.strip()
    match = re.search(r"(?:twitter|x)\.com/([^/]+)/status/(\d+)", clean)
    if match:
        return match.group(1), match.group(2)
    return "", ""


class EngagementService:
    def __init__(
        self,
        settings: Settings,
        llm: LLMService,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        publisher: BraveCDPPublisher | None = None,
        clock=None,  # type: ignore[no-untyped-def]
    ) -> None:
        self.settings = settings
        self.llm = llm
        self.session_factory = session_factory
        self.publisher = publisher or BraveCDPPublisher(settings, session_factory, clock=clock)
        self.clock = clock or (lambda: datetime.now(UTC))

    async def generate_bangers(
        self,
        target_text: str,
        *,
        target_author: str = "",
        context: str = "",
    ) -> dict[str, str]:
        """Generate varied, concise responses without inventing facts or imitating accounts."""
        clean_text = target_text.strip()
        if not clean_text:
            raise ValueError("target_text cannot be empty")

        system_prompt = (
            "You are @ssh_bugs on X, an original Indian internet voice.\n"
            "Draft distinct, useful responses to a viral post. Never imitate another named account.\n\n"
            "YOUR VOICE & IDENTITY:\n"
            "- Ultra-relatable, sharp, conversational, desi internet native.\n"
            "- Use natural Hinglish (Roman Hindi mixed with English), with a specific useful observation about this post.\n"
            "- Add context or a grounded interpretation; do not repeat the source, beg for engagement, or invent market figures.\n"
            "- You can be dry, funny, direct, or analytical, but never invent facts or provoke abuse.\n"
            "- ZERO AI FLUFF: Never say 'delve', 'testament to', 'game changer', 'it remains to be seen', 'in my opinion'.\n"
            "- ZERO HASHTAGS: Never include hashtags or robotic emojis.\n\n"
            "THE 5 REQUIRED ALL-ROUNDER STYLES:\n"
            "1. SARCASTIC (Max 180 chars): Witty, dry reality-check cutting through the PR or hypocrisy with conversational irony.\n"
            "2. STRONG_TAKE (Max 200 chars): A clear opinion grounded only in the supplied post and context.\n"
            "3. BAKCHODI (Max 180 chars): Pure desi group-chat humor, relatable adulting/office/life observation, deadpan punchline.\n"
            "4. QUOTE_TWEET (Max 180 chars): A specific, original caption that adds a clear observation to the quoted post.\n"
            "   Do not use generic templates such as 'bro thinks...', 'bro thought...', 'this guy really...', or 'we are so back'.\n"
            "   Start from a concrete detail in the target post; vary the sentence shape and avoid canned internet slang.\n"
            "5. VALUE_ADD (Max 220 chars): The unspoken financial reality, hidden cost, or hard metrics.\n\n"
            "OUTPUT FORMAT (Strict):\n"
            "SARCASTIC: <text under 180 chars>\n"
            "STRONG_TAKE: <text under 200 chars>\n"
            "BAKCHODI: <text under 180 chars>\n"
            "QUOTE_TWEET: <text under 180 chars>\n"
            "VALUE_ADD: <text under 220 chars>"
        )

        user_content = (
            f'TARGET TWEET:\n"""{clean_text}"""\n'
            + (f"TARGET AUTHOR: @{target_author}\n" if target_author else "")
            + (f"ADDITIONAL CONTEXT: {context}\n" if context else "")
            + "Draft the all-rounder bangers now:"
        )

        resp = await self.llm.generate(
            [
                LLMMessage(role="system", content=system_prompt),
                LLMMessage(role="user", content=user_content),
            ],
            operation="generate_bangers",
            temperature=0.82,
            max_tokens=400,
        )

        raw = resp.text.strip()
        parsed: dict[str, str] = {
            "sarcastic": "",
            "rage_bait": "",
            "bakchodi": "",
            "quote_tweet": "",
            "value_add": "",
        }

        for line in raw.splitlines():
            line_str = line.strip()
            if line_str.upper().startswith("SARCASTIC:"):
                parsed["sarcastic"] = line_str[10:].strip().strip('"').strip("'")
            elif line_str.upper().startswith("STRONG_TAKE:"):
                parsed["rage_bait"] = line_str[12:].strip().strip('"').strip("'")
            elif line_str.upper().startswith("BAKCHODI:"):
                parsed["bakchodi"] = line_str[9:].strip().strip('"').strip("'")
            elif line_str.upper().startswith("QUOTE_TWEET:"):
                parsed["quote_tweet"] = line_str[12:].strip().strip('"').strip("'")
            elif line_str.upper().startswith("VALUE_ADD:"):
                parsed["value_add"] = line_str[10:].strip().strip('"').strip("'")

        # Fallback if raw text lacked keys
        if not parsed["sarcastic"]:
            valid_lines = [
                line.strip().strip('"') for line in raw.splitlines() if len(line.strip()) > 10
            ]
            if valid_lines:
                parsed["sarcastic"] = valid_lines[0]
            if len(valid_lines) > 1:
                parsed["rage_bait"] = valid_lines[1]
            if len(valid_lines) > 2:
                parsed["quote_tweet"] = valid_lines[2]
            if len(valid_lines) > 3:
                parsed["bakchodi"] = valid_lines[3]
            if len(valid_lines) > 4:
                parsed["value_add"] = valid_lines[4]

        return parsed

    async def create_engagement_draft(
        self,
        account_id: int,
        target_post_url: str,
        content: str,
        *,
        action: Literal["reply", "quote"] = "reply",
        style: str = "sarcastic",
        operator_approved: bool = False,
    ) -> Draft:
        """Create and persist a draft for a reply or quote-tweet."""
        author, post_id = extract_tweet_metadata(target_post_url)
        key = f"engagement:{action}:{account_id}:{post_id}:{int(self.clock().timestamp())}"

        policy_report: dict[str, Any] = {
            "action": action,
            "style": style,
            "target_post_url": target_post_url,
            "target_author": author,
            "target_post_id": post_id,
            "source": "operator_command" if operator_approved else "autonomous_discovery",
            "operator_approved": bool(operator_approved),
            "zero_cost": True,
        }
        if action == "quote":
            policy_report["quoted_post_url"] = target_post_url

        verification_report: dict[str, Any] = {
            "passed": bool(operator_approved),
            "claims": [],
            "unverified_facts": 0,
            "operator_approved": bool(operator_approved),
            "manual_review_required": not bool(operator_approved),
        }

        async with self.session_factory() as session:
            draft = await DraftRepository.create(
                session,
                account_id=account_id,
                kind="reply" if action == "reply" else "original",
                status=DRAFT_APPROVED if operator_approved else DRAFT_NEEDS_REVIEW,
                idempotency_key=key,
                topic=f"Engagement on @{author}: {post_id}",
                title=f"Engagement on @{author}",
                body=content.strip(),
                thread_parts=[],
                tone=style,
                rationale=f"High-impact {action} engagement targeting @{author}",
                source_document_ids=[],
                in_reply_to_post_id=post_id if action == "reply" else None,
                target_author_handle=author if author else None,
                verification_report=verification_report,
                policy_report=policy_report,
            )
            await session.commit()
            return draft

    async def publish_engagement(self, draft_or_id: int | Draft) -> PublishResult:
        """Publish an approved reply or quote draft directly via Brave CDP."""
        target_draft: Draft
        if isinstance(draft_or_id, Draft):
            target_draft = draft_or_id
        else:
            async with self.session_factory() as session:
                loaded = await session.get(Draft, draft_or_id)
                if loaded is None:
                    raise ValueError(f"Draft {draft_or_id} not found")
                target_draft = loaded

        parts = [target_draft.body]
        is_approved = (
            target_draft.status == DRAFT_APPROVED
            or (
                isinstance(target_draft.policy_report, dict)
                and target_draft.policy_report.get("operator_approved")
            )
            or (
                self.settings.outbound_engagement_enabled
                and not self.settings.dry_run
                and self.settings.publishing_enabled
            )
        )
        if not is_approved:
            return PublishResult(
                status="blocked",
                draft_id=target_draft.id,
                reasons=["engagement draft requires explicit operator approval"],
            )

        if target_draft.status != DRAFT_APPROVED:
            target_draft.status = DRAFT_APPROVED
            async with self.session_factory() as session:
                db_draft = await session.get(Draft, target_draft.id)
                if db_draft:
                    db_draft.status = DRAFT_APPROVED
                    await session.commit()

        return await self.publisher.publish(target_draft, parts)

    async def repost(self, target_post_url: str) -> dict[str, Any]:
        """Directly retweet/repost a target tweet via Brave browser."""
        return await self.publisher.repost(target_post_url)

    async def like(self, target_post_url: str) -> dict[str, Any]:
        """Like a target tweet via Brave browser (natural human engagement)."""
        return await self.publisher.like(target_post_url)

    async def scan_handles_for_candidates(
        self, handles: list[str], limit_per_handle: int = 2
    ) -> list[dict[str, Any]]:
        """Scan target accounts for their latest breaking tweets."""
        candidates: list[dict[str, Any]] = []
        for handle in handles:
            clean = handle.strip().lstrip("@")
            if not clean:
                continue
            tweets = await self.publisher.scan_profile_tweets(clean, limit=limit_per_handle)
            candidates.extend(tweets)
        return rank_viral_candidates(
            candidates,
            self.settings.engagement_min_impressions,
            allow_below_threshold=self.settings.outbound_allow_below_threshold,
        )
