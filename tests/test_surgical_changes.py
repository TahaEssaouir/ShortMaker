"""Regression checks for the 2026-12 studio surgery.

Goals:
1. Face-focus profile modal must escape its glass panel (React portal).
2. Studio Shorts count must offer 20 as the maximum (front + back).
3. Subtitles must no longer be configurable in the studio UI.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "shortmaker-frontend"
sys.path.insert(0, str(ROOT))


class StudioSurgeryTests(unittest.TestCase):
    def read(self, relative: str) -> str:
        return (FRONT / relative).read_text(encoding="utf-8")

    def test_modal_uses_portal(self) -> None:
        source = self.read("components/ui.tsx")
        self.assertIn("createPortal", source, "Modal must render through a portal")
        self.assertIn("document.body", source)

    def test_settings_offer_twenty_shorts(self) -> None:
        source = self.read("components/settings-panel.tsx")
        self.assertIn("[3, 5, 10, 20]", source, "20 must be a selectable count")
        self.assertIn('20: "Maximum"', source, "20 must be labelled as the maximum")

    def test_settings_hide_subtitles(self) -> None:
        source = self.read("components/settings-panel.tsx")
        self.assertNotIn("Style de sous-titres", source)
        self.assertNotIn("Sous-titres incrustés", source)
        self.assertNotIn("STYLE_OPTIONS", source)

    def test_page_sends_subtitles_disabled(self) -> None:
        source = self.read("app/page.tsx")
        self.assertIn('subtitleStyle: "none"', source)
        self.assertNotIn("setSubtitleStyle", source)

    def test_backend_accepts_twenty(self) -> None:
        from app import config

        self.assertIn(20, config.MAX_HIGHLIGHTS)

    def test_backend_error_message_mentions_twenty(self) -> None:
        source = (ROOT / "app/routers/jobs.py").read_text(encoding="utf-8")
        self.assertTrue(
            re.search(r"3, 5, 10 ou 20", source),
            "Validation message must list 20",
        )

    def test_provider_configuration_is_centralized(self) -> None:
        from app import config

        self.assertTrue(config.GROQ_TRANSCRIPTION_MODEL)
        self.assertTrue(config.CLOUDFLARE_WHISPER_MODEL.startswith("@cf/"))
        self.assertTrue(config.OPENROUTER_ANALYSIS_MODEL)
        self.assertTrue(config.GEMINI_FALLBACK_MODEL)
        self.assertGreaterEqual(config.PROVIDER_MAX_ATTEMPTS, 1)


if __name__ == "__main__":
    unittest.main()
