"""The comparison itself: it must be able to fail, and never write a baseline unasked."""

import io
from pathlib import Path

import allure
import pytest
from PIL import Image

from tests.ui.visual import compare

pytestmark = [pytest.mark.ui, pytest.mark.visual]


@pytest.fixture(autouse=True)
def _clean_ui() -> None:
    """No browser, server or database here."""


@pytest.fixture(autouse=True)
def antifraud() -> None: ...


@pytest.fixture
def attached(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    names: list[str] = []

    def attach(_: bytes, name: str, attachment_type: object) -> None:
        names.append(name)

    attach.PNG = None  # type: ignore[attr-defined]
    monkeypatch.setattr(allure, "attach", attach)
    return names


def picture(changed_pixels: int = 0, size: tuple[int, int] = (100, 100)) -> bytes:
    image = Image.new("RGB", size, "white")
    for i in range(changed_pixels):  # scattered: a block could pass for anti-aliasing
        image.putpixel((i * 7 % size[0], i * 3 % size[1]), (0, 0, 0))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
def baseline(tmp_path: Path) -> Path:
    path = tmp_path / "screen.png"
    path.write_bytes(picture())
    return path


@pytest.mark.parametrize("changed", [0, 10])
def test_up_to_a_thousandth_of_the_pixels_may_differ(baseline: Path, changed: int) -> None:
    compare(picture(changed), baseline, update=False)


def test_more_than_that_fails_with_the_evidence(baseline: Path, attached: list[str]) -> None:
    with pytest.raises(AssertionError, match=r"0\.11% of the pixels differ"):
        compare(picture(11), baseline, update=False)
    assert attached == ["expected", "actual", "diff"]


def test_another_size_fails(baseline: Path, attached: list[str]) -> None:
    with pytest.raises(AssertionError, match="size"):
        compare(picture(size=(100, 101)), baseline, update=False)
    assert attached == ["expected", "actual"]


def test_a_missing_baseline_fails_and_is_not_written(tmp_path: Path, attached: list[str]) -> None:
    path = tmp_path / "new.png"
    with pytest.raises(AssertionError, match="--update-baselines"):
        compare(picture(), path, update=False)
    assert not path.exists()
    assert attached == ["actual"]


def test_updating_writes_the_picture(baseline: Path) -> None:
    compare(picture(500), baseline, update=True)
    assert baseline.read_bytes() == picture(500)
