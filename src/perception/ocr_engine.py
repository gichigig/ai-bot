"""OCR text extraction engine with bounding box mapping and graceful fallbacks."""
from dataclasses import dataclass
import subprocess
import shutil
from typing import List, Optional

from src.perception.screen_capture import CapturedScreen


@dataclass
class OCRBlock:
    """Represents recognized text with spatial bounding coordinates."""
    text: str
    x: int
    y: int
    w: int
    h: int
    confidence: float

    @property
    def center(self) -> tuple:
        return (self.x + self.w // 2, self.y + self.h // 2)


class OCREngine:
    """Performs optical character recognition and coordinate mapping."""

    def __init__(self, tesseract_cmd: Optional[str] = None):
        self.tesseract_cmd = tesseract_cmd or shutil.which("tesseract")
        self._mock_blocks: List[OCRBlock] = []

    def set_mock_blocks(self, blocks: List[OCRBlock]) -> None:
        """Inject mock OCR blocks for testing and simulated environments."""
        self._mock_blocks = blocks

    def is_tesseract_available(self) -> bool:
        """Check if tesseract binary is installed and executable."""
        return self.tesseract_cmd is not None

    def extract_text_blocks(self, screen: CapturedScreen) -> List[OCRBlock]:
        """
        Extract text blocks with screen coordinates from captured image.
        Maps coordinates back to original unscaled desktop coordinates.
        """
        # If mock blocks are registered, return them
        if self._mock_blocks:
            return self._mock_blocks

        # Fallback if tesseract binary is not installed
        if not self.is_tesseract_available():
            return []

        # Tesseract TSV parsing (if installed)
        try:
            cmd = [self.tesseract_cmd, "stdin", "stdout", "tsv"]
            proc = subprocess.run(
                cmd,
                input=screen.image_bytes,
                capture_output=True,
                check=True,
                timeout=5.0,
            )
            return self._parse_tsv_output(proc.stdout.decode("utf-8", errors="ignore"), screen)
        except Exception:
            return []

    def find_text(self, screen: CapturedScreen, search_term: str) -> List[OCRBlock]:
        """Search for specific words or phrases in the captured screen."""
        blocks = self.extract_text_blocks(screen)
        term = search_term.lower().strip()
        return [b for b in blocks if term in b.text.lower()]

    def _parse_tsv_output(self, tsv_data: str, screen: CapturedScreen) -> List[OCRBlock]:
        """Parse tsv output from tesseract and scale coordinates back to desktop resolution."""
        results = []
        lines = tsv_data.strip().split("\n")
        if len(lines) < 2:
            return results

        # Header: level, page_num, block_num, par_num, line_num, word_num, left, top, width, height, conf, text
        for line in lines[1:]:
            parts = line.split("\t")
            if len(parts) >= 12:
                text = parts[11].strip()
                conf_str = parts[10].strip()
                if not text or conf_str == "-1":
                    continue

                try:
                    conf = float(conf_str)
                    raw_x = int(parts[6])
                    raw_y = int(parts[7])
                    raw_w = int(parts[8])
                    raw_h = int(parts[9])

                    # Scale back to desktop resolution
                    orig_x, orig_y = screen.scale_to_original(raw_x, raw_y)
                    orig_w, orig_h = screen.scale_to_original(raw_w, raw_h)

                    results.append(OCRBlock(
                        text=text,
                        x=orig_x,
                        y=orig_y,
                        w=orig_w,
                        h=orig_h,
                        confidence=conf,
                    ))
                except (ValueError, IndexError):
                    continue

        return results
