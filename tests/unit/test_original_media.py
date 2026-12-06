from pathlib import Path

import pytest

from app.growth.original_media import generate_text_card


def test_generate_text_card_is_local_and_provenanced(tmp_path: Path) -> None:
    asset = generate_text_card("The group chat is the real project manager.", tmp_path, topic="tech")
    assert asset.path.exists()
    assert asset.path.suffix == ".png"
    assert asset.media_type == "image/png"
    assert asset.provenance == "generated_locally_from_operator_supplied_text"
    assert "third-party" in asset.license


def test_generate_text_card_rejects_empty_text(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        generate_text_card("  ", tmp_path)

