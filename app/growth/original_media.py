"""Generate review-stage original visual cards without fetching third-party media.

The generator deliberately creates a simple branded text card locally.  It does
not download, transform, or republish somebody else's image/video, and it never
publishes the result.  The returned metadata is suitable for attaching to a
draft so an operator can see that the asset is original and locally generated.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class OriginalMedia:
    path: Path
    media_type: str
    provenance: str
    license: str


def generate_text_card(
    text: str,
    output_dir: Path,
    *,
    language: str = "en",
    topic: str = "original_observation",
) -> OriginalMedia:
    """Create a 1200x675 PNG card for operator review.

    Pillow is imported lazily so the rest of the agent remains usable when the
    optional image dependency is unavailable.  Text is wrapped before drawing;
    no remote content is embedded in the file.
    """

    cleaned = " ".join(text.split()).strip()
    if not cleaned:
        raise ValueError("text must not be empty")
    if len(cleaned) > 600:
        raise ValueError("text is too long for an original visual card")

    from PIL import Image, ImageDraw, ImageFont

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe_topic = "".join(ch if ch.isalnum() else "_" for ch in topic.lower())[:40]
    path = output_dir / f"original_card_{safe_topic or 'post'}_{stamp}.png"

    image = Image.new("RGB", (1200, 675), (16, 18, 27))
    draw = ImageDraw.Draw(image)
    accent = (99, 102, 241)
    draw.rounded_rectangle((55, 55, 1145, 620), radius=28, outline=accent, width=4)
    draw.text((95, 92), "ORIGINAL OBSERVATION", fill=(165, 180, 252))
    draw.text((95, 570), f"{language.upper()} · REVIEW DRAFT", fill=(148, 163, 184))

    font: Any = None
    for font_path in (
        "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ):
        try:
            font = ImageFont.truetype(font_path, 48)
            break
        except OSError:
            continue
    if font is None:
        # Pillow 10+ supports a sized bitmap fallback; avoid silently creating
        # an unreadably tiny card when a system TTF is unavailable.
        try:
            font = ImageFont.load_default(size=48)
        except TypeError:  # pragma: no cover - compatibility with old Pillow
            font = ImageFont.load_default()

    lines = textwrap.wrap(cleaned, width=30)
    y = 215 - max(0, len(lines) - 4) * 14
    for line in lines[:7]:
        draw.text((95, y), line, fill=(248, 250, 252), font=font)
        y += 58
    image.save(path, format="PNG", optimize=True)
    return OriginalMedia(
        path=path,
        media_type="image/png",
        provenance="generated_locally_from_operator_supplied_text",
        license="original_asset; no third-party media embedded",
    )

