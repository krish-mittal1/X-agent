"""Generate an original visual card for manual review; never publishes."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.growth.original_media import generate_text_card


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", required=True)
    parser.add_argument("--output-dir", default=".temp_media/original")
    parser.add_argument("--language", default="en")
    parser.add_argument("--topic", default="original_observation")
    args = parser.parse_args()
    asset = generate_text_card(
        args.text,
        Path(args.output_dir),
        language=args.language,
        topic=args.topic,
    )
    print({"path": str(asset.path), "media_type": asset.media_type, "provenance": asset.provenance, "license": asset.license})


if __name__ == "__main__":
    main()

