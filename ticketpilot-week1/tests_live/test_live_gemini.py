"""Live Gemini API integration tests (separate from offline unit tests).

Run locally after configuring `.env` with `python configure_gemini.py`:
    python -m unittest discover -s tests_live -v
"""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import main  # noqa: E402


def _require_live_client():
    if main.genai is None or main.types is None or main.load_dotenv is None:
        raise unittest.SkipTest(
            "Live dependencies not installed. Run: pip install -r requirements.txt"
        )
    try:
        config = main.load_config()
    except main.TicketPilotError as exc:
        raise unittest.SkipTest(f"Live Gemini configuration missing: {exc}") from exc
    return config, main.genai.Client(api_key=config.api_key)


class TestLiveGeminiIntegration(unittest.TestCase):
    """Live API tests for connection verification and Scenarios A, B, and C."""

    def test_live_connection_check(self) -> None:
        config, client = _require_live_client()
        stdout_buf = io.StringIO()
        with redirect_stdout(stdout_buf):
            result = main.verify_gemini_connection(
                client=client,
                model=config.model,
                api_key=config.api_key,
                genai_module=main.genai,
            )
        self.assertTrue(result["success"], msg=result.get("details", "Connection failed"))

    def test_live_scenario_a_known_order_a123(self) -> None:
        config, client = _require_live_client()
        stdout_buf = io.StringIO()
        with redirect_stdout(stdout_buf):
            answer = main.run_ticketpilot(
                user_query="What's the status of order A123?",
                client=client,
                model=config.model,
                genai_types=main.types,
            )
        output = stdout_buf.getvalue()
        self.assertIn("lookup_order_status", output)
        self.assertIn("A123", output)
        self.assertIn("Shipped", output)
        self.assertIn("2026-12-15", output)
        self.assertIn("Shipped", answer)

    def test_live_scenario_b_known_order_b456(self) -> None:
        config, client = _require_live_client()
        stdout_buf = io.StringIO()
        with redirect_stdout(stdout_buf):
            answer = main.run_ticketpilot(
                user_query="Where is my order B456?",
                client=client,
                model=config.model,
                genai_types=main.types,
            )
        output = stdout_buf.getvalue()
        self.assertIn("lookup_order_status", output)
        self.assertIn("B456", output)
        self.assertIn("Processing", output)
        self.assertIn("Processing", answer)

    def test_live_scenario_c_unknown_order_z999(self) -> None:
        config, client = _require_live_client()
        stdout_buf = io.StringIO()
        with redirect_stdout(stdout_buf):
            answer = main.run_ticketpilot(
                user_query="What's the status of order Z999?",
                client=client,
                model=config.model,
                genai_types=main.types,
            )
        output = stdout_buf.getvalue()
        self.assertIn("lookup_order_status", output)
        self.assertIn('"found": false', output)
        self.assertTrue(
            "not found" in answer.lower() or "could not find" in answer.lower() or "no order" in answer.lower(),
            msg=f"Expected not-found explanation, got: {answer}",
        )


if __name__ == "__main__":
    unittest.main()
