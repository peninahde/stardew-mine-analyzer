"""Checks that the Tesseract OCR program is installed."""

import pytesseract

from mine_analyzer.video import VideoError


def require_tesseract() -> None:
    try:
        pytesseract.get_tesseract_version()
    except (pytesseract.TesseractNotFoundError, OSError) as error:
        raise VideoError(
            "Tesseract OCR was not found. Install it (macOS: brew install tesseract) and try again."
        ) from error
