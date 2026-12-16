"""Regression tests for the multi-provider fallback pipeline.

Covers the Groq -> Cloudflare transcription chain and the
OpenRouter -> Gemini analysis chain, including retry/backoff behaviour.
"""

from __future__ import annotations

import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import analysis, transcription
from app.services.providers import ProviderChain, ProviderError


class ProviderChainTests(unittest.TestCase):
    def test_retryable_error_retries_then_falls_back(self) -> None:
        calls = {"primary": 0, "secondary": 0}

        def primary() -> str:
            calls["primary"] += 1
            raise ProviderError(
                "primary", "429 rate limit", retryable=True, status=429
            )

        def secondary() -> str:
            calls["secondary"] += 1
            return "ok"

        chain = ProviderChain(
            [("primary", primary), ("secondary", secondary)],
            operation="Test",
            logger=logging.getLogger("test.providers"),
            attempts=3,
            base_delay=0,
        )
        with mock.patch("app.services.providers.time.sleep"):
            self.assertEqual(chain.call(), "ok")

        self.assertEqual(calls["primary"], 3)
        self.assertEqual(calls["secondary"], 1)

    def test_permanent_error_switches_immediately(self) -> None:
        calls = {"primary": 0, "secondary": 0}

        def primary() -> str:
            calls["primary"] += 1
            raise ProviderError("primary", "401 unauthorized", retryable=False, status=401)

        def secondary() -> str:
            calls["secondary"] += 1
            return "ok"

        chain = ProviderChain(
            [("primary", primary), ("secondary", secondary)],
            operation="Test",
            logger=logging.getLogger("test.providers"),
            attempts=3,
            base_delay=0,
        )
        self.assertEqual(chain.call(), "ok")
        self.assertEqual(calls["primary"], 1)
        self.assertEqual(calls["secondary"], 1)

    def test_fallback_is_sticky_between_calls(self) -> None:
        calls = {"primary": 0, "secondary": 0}

        def primary() -> str:
            calls["primary"] += 1
            raise ProviderError("primary", "503 unavailable", retryable=True, status=503)

        def secondary() -> str:
            calls["secondary"] += 1
            return "ok"

        chain = ProviderChain(
            [("primary", primary), ("secondary", secondary)],
            operation="Test",
            logger=logging.getLogger("test.providers"),
            attempts=2,
            base_delay=0,
        )
        with mock.patch("app.services.providers.time.sleep"):
            self.assertEqual(chain.call(), "ok")
            self.assertEqual(chain.call(), "ok")

        self.assertEqual(calls["primary"], 2)
        self.assertEqual(calls["secondary"], 2)


class CloudflareTranscriptionTests(unittest.TestCase):
    def test_words_are_grouped_into_offset_segments(self) -> None:
        words = [
            {"word": " Bonjour", "start": 0.1, "end": 0.5},
            {"word": " tout", "start": 0.5, "end": 0.8},
            {"word": " le", "start": 0.8, "end": 1.0},
            {"word": " monde.", "start": 1.0, "end": 1.5},
            {"word": " Ensuite", "start": 3.0, "end": 3.5},
            {"word": " on", "start": 3.5, "end": 3.7},
            {"word": " continue.", "start": 3.7, "end": 4.2},
        ]

        segments = transcription._segments_from_cloudflare(words, "", 10.0, 30.0)

        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0]["text"], "Bonjour tout le monde.")
        self.assertAlmostEqual(segments[0]["start"], 10.1, places=3)
        self.assertAlmostEqual(segments[0]["end"], 11.5, places=3)
        self.assertEqual(segments[1]["text"], "Ensuite on continue.")
        self.assertAlmostEqual(segments[1]["start"], 13.0, places=3)

    def test_text_only_response_uses_audio_duration(self) -> None:
        segments = transcription._segments_from_cloudflare([], "Bonjour", 5.0, 12.0)

        self.assertEqual(
            segments,
            [{"start": 5.0, "end": 17.0, "text": "Bonjour"}],
        )

    def test_cloudflare_call_posts_binary_and_parses_envelope(self) -> None:
        captured: dict[str, object] = {}

        class FakeResponse:
            status_code = 200

            @staticmethod
            def json() -> dict:
                return {
                    "success": True,
                    "result": {
                        "text": "Bonjour.",
                        "words": [{"word": " Bonjour.", "start": 0.0, "end": 1.0}],
                    },
                }

        def fake_post(url: str, **kwargs: object) -> FakeResponse:
            captured["url"] = url
            captured["headers"] = kwargs["headers"]
            captured["data"] = kwargs["data"]
            captured["timeout"] = kwargs["timeout"]
            return FakeResponse()

        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "chunk.mp3"
            audio.write_bytes(b"audio-bytes")
            with mock.patch.object(transcription, "CLOUDFLARE_ACCOUNT_ID", "account"), \
                mock.patch.object(transcription, "CLOUDFLARE_API_TOKEN", "token"), \
                mock.patch.object(transcription, "CLOUDFLARE_WHISPER_MODEL", "@cf/openai/whisper"), \
                mock.patch.object(transcription, "PROVIDER_TIMEOUT_SECONDS", 45), \
                mock.patch("app.services.transcription.requests.post", side_effect=fake_post):
                segments = transcription._call_cloudflare(audio, 0.0, 1.0)

        self.assertIn("/accounts/account/ai/run/@cf/openai/whisper", captured["url"])
        self.assertEqual(
            captured["headers"]["Authorization"], "Bearer token"
        )
        self.assertEqual(captured["data"], b"audio-bytes")
        self.assertEqual(captured["timeout"], 45)
        self.assertEqual(segments[0]["text"], "Bonjour.")

    def test_transcription_falls_back_and_stays_on_cloudflare(self) -> None:
        primary = mock.Mock(
            side_effect=ProviderError(
                "groq", "401 unauthorized", retryable=False, status=401
            )
        )
        secondary = mock.Mock(
            return_value=[{"start": 0.0, "end": 1.0, "text": "ok"}]
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "audio.mp3"
            audio.write_bytes(b"audio")
            chunks = [root / "chunk_000.mp3", root / "chunk_001.mp3"]
            for chunk in chunks:
                chunk.write_bytes(b"chunk")

            with mock.patch.object(
                transcription,
                "_transcription_providers",
                return_value=[("groq", primary), ("cloudflare", secondary)],
            ), mock.patch.object(
                transcription, "_audio_duration", return_value=10.0
            ), mock.patch.object(
                transcription, "MAX_TRANSCRIPTION_BYTES", 1
            ), mock.patch.object(
                transcription, "_split_audio", return_value=chunks
            ):
                segments = transcription.transcribe(audio, root)

        self.assertEqual(primary.call_count, 1)
        self.assertEqual(secondary.call_count, 2)
        self.assertEqual(len(segments), 2)


class AnalysisFallbackTests(unittest.TestCase):
    def test_openrouter_parses_json_response(self) -> None:
        captured: dict[str, object] = {}

        class FakeResponse:
            status_code = 200
            text = ""

            @staticmethod
            def json() -> dict:
                return {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '{"shorts": [{"titre": "Moment", '
                                    '"start_time": 10, "end_time": 20, "score": 9}]}'
                                )
                            }
                        }
                    ]
                }

        def fake_post(url: str, **kwargs: object) -> FakeResponse:
            captured["url"] = url
            captured["headers"] = kwargs["headers"]
            captured["json"] = kwargs["json"]
            captured["timeout"] = kwargs["timeout"]
            return FakeResponse()

        with mock.patch.object(analysis, "OPENROUTER_API_KEY", "key"), \
            mock.patch.object(analysis, "OPENROUTER_ANALYSIS_MODEL", "openrouter/free"), \
            mock.patch.object(analysis, "PROVIDER_TIMEOUT_SECONDS", 30), \
            mock.patch("app.services.analysis.requests.post", side_effect=fake_post):
            highlights = analysis._call_openrouter("prompt", 120.0)

        self.assertEqual(captured["url"], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(captured["headers"]["Authorization"], "Bearer key")
        self.assertEqual(captured["json"]["model"], "openrouter/free")
        self.assertEqual(captured["timeout"], 30)
        self.assertEqual(highlights[0]["title"], "Moment")

    def test_openrouter_invalid_json_is_permanent(self) -> None:
        class FakeResponse:
            status_code = 200
            text = "not json"

            @staticmethod
            def json() -> dict:
                return {"choices": [{"message": {"content": "not json"}}]}

        with mock.patch.object(analysis, "OPENROUTER_API_KEY", "key"), \
            mock.patch.object(analysis, "OPENROUTER_ANALYSIS_MODEL", "openrouter/free"), \
            mock.patch("app.services.analysis.requests.post", return_value=FakeResponse()):
            with self.assertRaises(ProviderError) as context:
                analysis._call_openrouter("prompt", 120.0)

        self.assertFalse(context.exception.retryable)

    def test_analysis_falls_back_to_gemini(self) -> None:
        primary = mock.Mock(
            side_effect=ProviderError(
                "openrouter", "401 unauthorized", retryable=False, status=401
            )
        )
        secondary = mock.Mock(
            return_value=[
                {"title": "Moment", "start": 10.0, "end": 20.0, "score": 9.0}
            ]
        )

        with mock.patch.object(
            analysis,
            "_analysis_providers",
            return_value=[("openrouter", primary), ("gemini", secondary)],
        ):
            highlights = analysis.analyze_transcription(
                [{"start": 0.0, "end": 10.0, "text": "Bonjour"}], 120.0
            )

        self.assertEqual(primary.call_count, 1)
        self.assertEqual(secondary.call_count, 1)
        self.assertEqual(highlights[0]["title"], "Moment")

    def test_gemini_rescues_deprecated_model_once(self) -> None:
        calls: list[str] = []

        class NotFound(Exception):
            code = 404

        class FakeModels:
            def generate_content(self, model: str, **kwargs: object) -> object:
                calls.append(model)
                if model == "retired":
                    raise NotFound("404 NOT_FOUND")
                return type(
                    "Response",
                    (),
                    {
                        "text": (
                            '{"shorts": [{"titre": "Moment", "start_time": 10, '
                            '"end_time": 20, "score": 9}]}'
                        )
                    },
                )()

        class FakeClient:
            models = FakeModels()

        with mock.patch.object(analysis, "GEMINI_FALLBACK_MODEL", "retired"), \
            mock.patch.object(analysis, "GEMINI_RESCUE_MODEL", "working"), \
            mock.patch.object(analysis, "_client", return_value=FakeClient()), \
            mock.patch.object(analysis, "_gemini_unavailable", set()):
            first = analysis._call_gemini("prompt", 120.0)
            second = analysis._call_gemini("prompt", 120.0)

        self.assertEqual(first[0]["title"], "Moment")
        self.assertEqual(second[0]["title"], "Moment")
        self.assertEqual(calls, ["retired", "working", "working"])


if __name__ == "__main__":
    unittest.main()
