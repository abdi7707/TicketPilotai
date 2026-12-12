"""Offline unit and mocked integration tests for TicketPilot AI."""

from __future__ import annotations

import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

# Ensure the project root is importable when running unittest from any cwd.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import main  # noqa: E402
from order_tools import ORDERS, lookup_order_status  # noqa: E402


class FakeGenAITypes:
    """Lightweight fake of `google.genai.types` for offline unit tests."""

    class FunctionDeclaration:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class Tool:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class AutomaticFunctionCallingConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class GenerateContentConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class Part:
        @staticmethod
        def from_text(text: str):
            return SimpleNamespace(text=text)

        @staticmethod
        def from_function_response(name: str, response: dict):
            return SimpleNamespace(
                function_response=SimpleNamespace(name=name, response=response)
            )

        @staticmethod
        def from_function_call(name: str, args: dict):
            return SimpleNamespace(
                function_call=SimpleNamespace(name=name, args=args)
            )

    class Content:
        def __init__(self, role: str, parts: list):
            self.role = role
            self.parts = parts


class TestOrderDatabase(unittest.TestCase):
    """Tests for the local order dictionary and lookup_order_status tool."""

    def test_database_contains_exactly_six_orders(self) -> None:
        self.assertEqual(len(ORDERS), 6)
        required_keys = {
            "order_id",
            "customer_name",
            "product",
            "status",
            "estimated_delivery",
        }
        for order_id, order in ORDERS.items():
            self.assertEqual(order["order_id"], order_id)
            self.assertEqual(set(order.keys()), required_keys)

    def test_a123_returns_correct_order(self) -> None:
        result = lookup_order_status("A123")
        self.assertTrue(result["found"])
        self.assertEqual(result["order_id"], "A123")
        self.assertEqual(result["customer_name"], "Maya Lin")
        self.assertEqual(result["product"], "Noise-Canceling Wireless Headphones")
        self.assertEqual(result["estimated_delivery"], "2026-12-15")

    def test_a123_has_expected_shipped_status(self) -> None:
        result = lookup_order_status("a123")  # Also verifies case-insensitivity
        self.assertTrue(result["found"])
        self.assertEqual(result["status"], "Shipped")

    def test_unknown_order_returns_found_false(self) -> None:
        result = lookup_order_status("Z999")
        self.assertEqual(
            result,
            {
                "found": False,
                "order_id": "Z999",
                "message": "Order not found",
            },
        )

    def test_invalid_or_empty_order_id_handled_safely(self) -> None:
        for bad_input in ("", "   ", "A!@#", "X"):
            with self.subTest(bad_input=bad_input):
                result = lookup_order_status(bad_input)
                self.assertFalse(result["found"])
                self.assertIn("Invalid order ID", result["message"])

        non_string_result = lookup_order_status(None)  # type: ignore[arg-type]
        self.assertFalse(non_string_result["found"])
        self.assertIn("must be a string", non_string_result["message"])


class TestAgentToolExecution(unittest.TestCase):
    """Tests for tool validation, error handling, and mocked Gemini cycle."""

    def test_unknown_tool_name_raises_error(self) -> None:
        with self.assertRaises(main.TicketPilotError) as ctx:
            main.validate_and_execute_tool("delete_database", {"order_id": "A123"})
        self.assertIn("Unknown tool requested by Gemini", str(ctx.exception))

    def test_invalid_arguments_raise_error(self) -> None:
        with self.assertRaises(main.TicketPilotError):
            main.validate_and_execute_tool("lookup_order_status", {})
        with self.assertRaises(main.TicketPilotError):
            main.validate_and_execute_tool(
                "lookup_order_status", {"order_id": 123}
            )
        with self.assertRaises(main.TicketPilotError):
            main.validate_and_execute_tool(
                "lookup_order_status", {"order_id": "A123", "extra": "bad"}
            )

    def test_missing_function_call_raises_clear_error(self) -> None:
        fake_response = SimpleNamespace(
            function_calls=[],
            text="I am not sure which order you mean.",
        )
        with self.assertRaises(main.TicketPilotError) as ctx:
            main.extract_function_call(fake_response)
        self.assertIn("did not return a function call", str(ctx.exception))

    def test_missing_api_key_raises_clear_error(self) -> None:
        with patch.object(main, "load_dotenv", return_value=None):
            with patch.dict(
                os.environ,
                {"GEMINI_API_KEY": "your_api_key_here", "GEMINI_MODEL": "gemini-2.5-flash"},
                clear=True,
            ):
                with self.assertRaises(main.TicketPilotError) as ctx:
                    main.load_config()
                self.assertIn("Missing GEMINI_API_KEY", str(ctx.exception))

    def test_mocked_gemini_tool_calling_cycle_known_order(self) -> None:
        model_turn = FakeGenAITypes.Content(
            role="model",
            parts=[
                FakeGenAITypes.Part.from_function_call(
                    name="lookup_order_status", args={"order_id": "A123"}
                )
            ],
        )
        first_response = SimpleNamespace(
            function_calls=[
                SimpleNamespace(name="lookup_order_status", args={"order_id": "A123"})
            ],
            candidates=[SimpleNamespace(content=model_turn)],
        )
        second_response = SimpleNamespace(
            text="Order A123 for Noise-Canceling Wireless Headphones is Shipped and estimated to arrive on 2026-12-15."
        )

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = [
            first_response,
            second_response,
        ]

        stdout_buffer = io.StringIO()
        with redirect_stdout(stdout_buffer):
            final_text = main.run_ticketpilot(
                user_query="What's the status of order A123?",
                client=mock_client,
                model="gemini-2.5-flash",
                genai_types=FakeGenAITypes,
            )

        output = stdout_buffer.getvalue()
        self.assertIn("STEP 1: Sending request to Gemini...", output)
        self.assertIn("STEP 2: Gemini requested a function call.", output)
        self.assertIn("lookup_order_status", output)
        self.assertIn("STEP 3: Executing Python function...", output)
        self.assertIn('"status": "Shipped"', output)
        self.assertIn("STEP 4: Sending tool result back to Gemini...", output)
        self.assertIn("2026-12-15", final_text)
        self.assertEqual(mock_client.models.generate_content.call_count, 2)

    def test_mocked_gemini_tool_calling_cycle_unknown_order(self) -> None:
        model_turn = FakeGenAITypes.Content(
            role="model",
            parts=[
                FakeGenAITypes.Part.from_function_call(
                    name="lookup_order_status", args={"order_id": "Z999"}
                )
            ],
        )
        first_response = SimpleNamespace(
            function_calls=[
                SimpleNamespace(name="lookup_order_status", args={"order_id": "Z999"})
            ],
            candidates=[SimpleNamespace(content=model_turn)],
        )
        second_response = SimpleNamespace(
            text="I could not find an order with ID Z999 in our records."
        )

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = [
            first_response,
            second_response,
        ]

        stdout_buffer = io.StringIO()
        with redirect_stdout(stdout_buffer):
            final_text = main.run_ticketpilot(
                user_query="What's the status of order Z999?",
                client=mock_client,
                model="gemini-2.5-flash",
                genai_types=FakeGenAITypes,
            )

        output = stdout_buffer.getvalue()
        self.assertIn('"found": false', output)
        self.assertIn("Order not found", output)
        self.assertIn("Z999", final_text)
        self.assertEqual(mock_client.models.generate_content.call_count, 2)

    def test_lookup_customer_and_chained_mocked_flow(self) -> None:
        from order_tools import lookup_customer

        cust = lookup_customer("maya.lin@example.com")
        self.assertTrue(cust["found"])
        self.assertEqual(cust["order_ids"], ["A123"])

        bad_cust = lookup_customer("not-an-email")
        self.assertFalse(bad_cust["found"])

        turn1 = SimpleNamespace(
            function_calls=[
                SimpleNamespace(
                    name="lookup_customer", args={"email": "maya.lin@example.com"}
                )
            ],
            candidates=[
                SimpleNamespace(
                    content=FakeGenAITypes.Content(
                        role="model",
                        parts=[
                            FakeGenAITypes.Part.from_function_call(
                                name="lookup_customer",
                                args={"email": "maya.lin@example.com"},
                            )
                        ],
                    )
                )
            ],
        )
        turn2 = SimpleNamespace(
            function_calls=[
                SimpleNamespace(
                    name="lookup_order_status", args={"order_id": "A123"}
                )
            ],
            candidates=[
                SimpleNamespace(
                    content=FakeGenAITypes.Content(
                        role="model",
                        parts=[
                            FakeGenAITypes.Part.from_function_call(
                                name="lookup_order_status", args={"order_id": "A123"}
                            )
                        ],
                    )
                )
            ],
        )
        turn3 = SimpleNamespace(
            function_calls=[],
            text="Maya Lin's order A123 is Shipped and arrives 2026-12-15.",
        )

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = [turn1, turn2, turn3]

        stdout_buffer = io.StringIO()
        with redirect_stdout(stdout_buffer):
            final_text = main.run_ticketpilot(
                user_query="Look up maya.lin@example.com and check her order status.",
                client=mock_client,
                model="gemini-3.5-flash-lite",
                genai_types=FakeGenAITypes,
            )

        output = stdout_buffer.getvalue()
        self.assertIn("lookup_customer", output)
        self.assertIn("lookup_order_status", output)
        self.assertIn("2026-12-15", final_text)
        self.assertEqual(mock_client.models.generate_content.call_count, 3)


if __name__ == "__main__":
    unittest.main()
