"""Turning a catalog image path into the URL that serves it."""

from __future__ import annotations

from pathlib import PurePosixPath

from api.modules.questionbank import api as questionbank


def image_url(relative_path: str) -> str:
    """
    Build the URL ``web.routes.images`` serves one prepared image at.

    Args:
        relative_path: Path as stored in the catalog: ``"images/q0001_question.png"``
            (relative to ``DATA_DIR``) for a PDF question, or
            ``"msexam01/AZ700_PA01_Q01_question.png"`` (relative to
            ``MSTESTS_DIR``) for an MS test question.
    """
    path = PurePosixPath(relative_path)
    if len(path.parts) == 2 and questionbank.ms_test_number(path.parts[0]) is not None:
        return f"/img/ms/{path.parts[0]}/{path.name}"
    return f"/img/{path.name}"
