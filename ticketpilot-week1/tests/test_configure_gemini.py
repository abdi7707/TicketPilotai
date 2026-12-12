"""Offline unit tests for configure_gemini.py and connection verification."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import configure_gemini  # noqa: E402
import main  # noqa: E402


class TestConfigureGemini(unittest.TestCase):
    """Tests for secure `.env` setup without touching real secrets."""

    def test_validate_api_key_rejects_empty_and_invalid_values(self) -> None:
        for bad_key in ("", "   ", "your_api_key_here", "short", "has space in key"):
            with self.subTest(bad_key=bad_key):
                valid, _ = configure_gemini.validate_api_key(bad_key)
                self.assertFalse(valid)

        valid_ok, msg_ok = configure_gemini.validate_api_key(
            "AIzaSyDummyValidLookingTestKey123456"
        )
        self.assertTrue(valid_ok)
        self.assertEqual(msg_ok, "")

    def test_creates_env_file_and_never_prints_secret(self) -> None:
        fake_secret = "AIzaSyDummyValidLookingTestKey123456"
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = configure_gemini.configure_environment(
                    env_path=env_path,
                    secret_prompt=lambda _: fake_secret,
                    text_prompt=lambda _: "",
                )

            self.assertEqual(rc, 0)
            written = env_path.read_text(encoding="utf-8")
            self.assertIn(f"GEMINI_API_KEY={fake_secret}", written)
            self.assertIn("GEMINI_MODEL=gemini-3.5-flash-lite", written)
            self.assertNotIn(fake_secret, stdout_buf.getvalue())

    def test_preserves_existing_settings_and_asks_before_replacing_key(self) -> None:
        existing_secret = "AIzaSyExistingTestKey000000000000000"
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text(
                f"# Custom comment\nCUSTOM_FLAG=true\nGEMINI_API_KEY={existing_secret}\n",
                encoding="utf-8",
            )

            stdout_buf = io.StringIO()
            with redirect_stdout(stdout_buf):
                rc = configure_gemini.configure_environment(
                    env_path=env_path,
                    secret_prompt=lambda _: "should_not_be_called",
                    text_prompt=lambda _: "n",
                )

            self.assertEqual(rc, 0)
            written = env_path.read_text(encoding="utf-8")
            self.assertIn("# Custom comment", written)
            self.assertIn("CUSTOM_FLAG=true", written)
            self.assertIn(f"GEMINI_API_KEY={existing_secret}", written)
            self.assertIn("GEMINI_MODEL=gemini-3.5-flash-lite", written)
            self.assertNotIn(existing_secret, stdout_buf.getvalue())


class TestConnectionVerification(unittest.TestCase):
    """Offline mocked tests for `--check-connection` reporting."""

    def test_verify_connection_success_never_exposes_key(self) -> None:
        secret = "AIzaSySecretKeyNeverPrint1234567890"
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = SimpleNamespace(text="OK")

        stdout_buf = io.StringIO()
        with redirect_stdout(stdout_buf):
            result = main.verify_gemini_connection(
                client=mock_client,
                model="gemini-3.5-flash-lite",
                api_key=secret,
                genai_module=SimpleNamespace(__version__="1.0.0-mock"),
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["model"], "gemini-3.5-flash-lite")
        self.assertIn("Status:      SUCCESS", stdout_buf.getvalue())
        self.assertNotIn(secret, stdout_buf.getvalue())

    def test_verify_connection_failure_categorizes_error_and_redacts_key(self) -> None:
        secret = "AIzaSySecretKeyNeverPrint1234567890"
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = RuntimeError(
            f"401 API key invalid: {secret}"
        )

        stdout_buf = io.StringIO()
        with redirect_stdout(stdout_buf):
            result = main.verify_gemini_connection(
                client=mock_client,
                model="gemini-3.5-flash-lite",
                api_key=secret,
                genai_module=SimpleNamespace(__version__="1.0.0-mock"),
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["error_category"], "AuthenticationError")
        self.assertIn("[REDACTED]", result["details"])
        self.assertNotIn(secret, stdout_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
