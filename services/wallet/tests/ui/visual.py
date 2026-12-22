"""Compare a screenshot with its committed baseline.

Playwright for Python has no visual assertion, so this is ours: pixelmatch ignores
anti-aliasing, and a small share of different pixels is tolerated. A baseline is only written
when asked for, never as a side effect of a test run.
"""

import io
from pathlib import Path

import allure
from PIL import Image
from pixelmatch.contrib.PIL import pixelmatch

MAX_DIFF_RATIO = 0.001
UPDATE = "--update-baselines"


def _attach(name: str, image: Image.Image) -> None:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    allure.attach(buffer.getvalue(), name=name, attachment_type=allure.attachment_type.PNG)


def compare(actual: bytes, baseline: Path, *, update: bool) -> None:
    if update:
        baseline.parent.mkdir(parents=True, exist_ok=True)
        baseline.write_bytes(actual)
        return
    shot = Image.open(io.BytesIO(actual)).convert("RGBA")
    if not baseline.exists():
        _attach("actual", shot)
        raise AssertionError(f"no baseline {baseline.name}: look at it, then run with {UPDATE}")
    expected = Image.open(baseline).convert("RGBA")
    if shot.size != expected.size:
        _attach("expected", expected)
        _attach("actual", shot)
        raise AssertionError(f"{baseline.name}: size {shot.size}, expected {expected.size}")
    diff = Image.new("RGBA", shot.size)
    different = pixelmatch(expected, shot, diff, threshold=0.1)
    ratio = different / (shot.width * shot.height)
    if ratio > MAX_DIFF_RATIO:
        for name, image in (("expected", expected), ("actual", shot), ("diff", diff)):
            _attach(name, image)
        raise AssertionError(f"{baseline.name}: {ratio:.2%} of the pixels differ")
