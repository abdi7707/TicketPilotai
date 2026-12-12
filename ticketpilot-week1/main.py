"""TicketPilot AI — Gemini-Powered Tool-Calling Agent.

Demonstrates manual function-calling control flow with Google's official
`google-genai` Python SDK so every reasoning and execution step is visible.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from order_tools import ALLOWED_TOOLS

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    from google import genai
    from google.genai import types
except ImportError:  # pragma: no cover
    genai = None
    types = None

SYSTEM_INSTRUCTION = (
    "You are TicketPilot AI, a helpful customer order support assistant. "
    "Whenever a user asks about a specific order, you MUST call the "
    "`lookup_order_status` tool with the order ID. "
    "If the user asks about a customer by email, call `lookup_customer` first "
    "to retrieve their order IDs, then call `lookup_order_status`. "
    "Never invent, guess, or assume order details, tracking statuses, or "
    "delivery dates. Base your final answer strictly on the tool result. "
    "If the tool reports `found: false`, clearly inform the user that the "
    "order or customer was not found and do not fabricate any information."
)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
_PLACEHOLDER_KEYS = {"", "your_api_key_here", "MY_GEMINI_API_KEY"}
_PLACEHOLDER_MODELS = {"your_supported_model_name"}


class TicketPilotError(Exception):
    """Domain-specific exception for user-friendly CLI error reporting."""


@dataclass(frozen=True)
class AppConfig:
    """Runtime configuration loaded from environment variables."""

    api_key: str
    model: str


def load_config() -> AppConfig:
    """Load and validate Gemini API configuration from `.env` and environment.

    Returns:
        An ``AppConfig`` containing a validated API key and model name.

    Raises:
        TicketPilotError: If ``python-dotenv`` is missing or required
            environment variables are missing or still set to placeholders.
    """
    if load_dotenv is not None:
        load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if api_key in _PLACEHOLDER_KEYS:
        raise TicketPilotError(
            "Missing GEMINI_API_KEY. Run `python configure_gemini.py` or create a "
            "`.env` file from `.env.example` with your Google AI Studio key."
        )

    raw_model = os.getenv("GEMINI_MODEL", "").strip()
    if raw_model in _PLACEHOLDER_MODELS:
        raise TicketPilotError(
            "Invalid GEMINI_MODEL placeholder. Set GEMINI_MODEL in your `.env` file "
            f"(for example: GEMINI_MODEL={DEFAULT_GEMINI_MODEL})."
        )

    model = raw_model or DEFAULT_GEMINI_MODEL
    return AppConfig(api_key=api_key, model=model)


def build_order_tools(genai_types: Any) -> list[Any]:
    """Build the Gemini Tool declaration list for TicketPilot.

    Keeping this in a helper makes it straightforward to add more tools
    in future multi-tool tasks.
    """
    lookup_declaration = genai_types.FunctionDeclaration(
        name="lookup_order_status",
        description=(
            "Look up the current shipping status of an order by its ID. "
            "Use this tool whenever the user asks about a specific order."
        ),
        parameters_json_schema={
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": (
                        "The unique order ID to look up, such as A123."
                    ),
                }
            },
            "required": ["order_id"],
        },
    )
    lookup_customer_declaration = genai_types.FunctionDeclaration(
        name="lookup_customer",
        description=(
            "Look up a customer profile and associated order IDs by email address."
        ),
        parameters_json_schema={
            "type": "object",
            "properties": {
                "email": {
                    "type": "string",
                    "description": (
                        "The customer's email address, such as maya.lin@example.com."
                    ),
                }
            },
            "required": ["email"],
        },
    )
    return [
        genai_types.Tool(
            function_declarations=[lookup_declaration, lookup_customer_declaration]
        )
    ]


def extract_function_call(response: Any) -> tuple[str, dict[str, Any]]:
    """Safely extract the first requested function name and arguments.

    Args:
        response: The response returned by ``client.models.generate_content``.

    Returns:
        A ``(function_name, arguments_dict)`` tuple.

    Raises:
        TicketPilotError: If Gemini did not request a function call or the
            function arguments are not a valid mapping.
    """
    function_calls = getattr(response, "function_calls", None)
    if not function_calls:
        direct_text = (getattr(response, "text", None) or "").strip()
        extra = f"\nModel text response:\n{direct_text}" if direct_text else ""
        raise TicketPilotError(
            "Gemini did not return a function call for this request." + extra
        )

    first_call = function_calls[0]
    function_name = getattr(first_call, "name", None)
    raw_args = getattr(first_call, "args", None)

    if not isinstance(function_name, str) or not function_name.strip():
        raise TicketPilotError("Gemini returned a function call without a valid name.")

    if raw_args is None:
        args_dict: dict[str, Any] = {}
    elif isinstance(raw_args, Mapping):
        args_dict = dict(raw_args)
    else:
        raise TicketPilotError(
            f"Invalid function arguments type: expected dict, got {type(raw_args).__name__}."
        )

    return function_name.strip(), args_dict


def validate_and_execute_tool(
    function_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Validate an allowlisted tool name and arguments, then execute it.

    Never executes arbitrary Python code or dynamic imports from model output.
    """
    tool_fn = ALLOWED_TOOLS.get(function_name)
    if tool_fn is None:
        raise TicketPilotError(
            f"Unknown tool requested by Gemini: '{function_name}'. "
            f"Allowed tools: {', '.join(sorted(ALLOWED_TOOLS.keys()))}."
        )

    if function_name == "lookup_order_status":
        allowed_keys = {"order_id"}
        unexpected_keys = set(arguments.keys()) - allowed_keys
        if unexpected_keys:
            raise TicketPilotError(
                "Invalid function arguments for lookup_order_status: "
                f"unexpected keys {sorted(unexpected_keys)}."
            )
        if "order_id" not in arguments:
            raise TicketPilotError(
                "Invalid function arguments: missing required 'order_id'."
            )
        order_id = arguments["order_id"]
        if not isinstance(order_id, str):
            raise TicketPilotError(
                "Invalid function arguments: 'order_id' must be a string."
            )
        return tool_fn(order_id=order_id)

    if function_name == "lookup_customer":
        allowed_keys = {"email"}
        unexpected_keys = set(arguments.keys()) - allowed_keys
        if unexpected_keys:
            raise TicketPilotError(
                "Invalid function arguments for lookup_customer: "
                f"unexpected keys {sorted(unexpected_keys)}."
            )
        if "email" not in arguments:
            raise TicketPilotError(
                "Invalid function arguments: missing required 'email'."
            )
        email = arguments["email"]
        if not isinstance(email, str):
            raise TicketPilotError(
                "Invalid function arguments: 'email' must be a string."
            )
        return tool_fn(email=email)

    raise TicketPilotError(f"Tool '{function_name}' has no argument validator.")


def run_ticketpilot(
    user_query: str,
    client: Any,
    model: str,
    genai_types: Any = types,
) -> str:
    """Execute the full manual Gemini tool-calling cycle for a user query.

    Args:
        user_query: Natural-language question from the user.
        client: Initialized ``google.genai.Client`` instance.
        model: Gemini model identifier (e.g., ``gemini-2.5-flash``).
        genai_types: Types module (injectable for offline unit testing).

    Returns:
        Gemini's final natural-language answer grounded in the tool output.
    """
    if not user_query or not user_query.strip():
        raise TicketPilotError("Please provide a non-empty question as an argument.")

    if genai_types is None:
        raise TicketPilotError(
            "Missing `google-genai` dependency. Run: pip install -r requirements.txt"
        )

    tools = build_order_tools(genai_types)
    config = genai_types.GenerateContentConfig(
        tools=tools,
        system_instruction=SYSTEM_INSTRUCTION,
        automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(
            disable=True
        ),
    )

    print("========== TICKETPILOT AI ==========\n")
    print("USER QUESTION:")
    print(f"{user_query}\n")
    print("STEP 1: Sending request to Gemini...\n")

    conversation_history: list[Any] = [
        genai_types.Content(
            role="user",
            parts=[genai_types.Part.from_text(text=user_query)],
        )
    ]

    try:
        current_response = client.models.generate_content(
            model=model,
            contents=user_query,
            config=config,
        )
    except Exception as exc:
        raise TicketPilotError(f"Gemini API request failed: {exc}") from exc

    # Require at least one tool call on the first turn per assignment contract.
    extract_function_call(current_response)

    max_tool_turns = 4
    tool_turns = 0
    while getattr(current_response, "function_calls", None) and tool_turns < max_tool_turns:
        tool_turns += 1
        function_name, arguments = extract_function_call(current_response)

        print("STEP 2: Gemini requested a function call.\n")
        print("TOOL:")
        print(f"{function_name}\n")
        print("ARGUMENTS:")
        print(f"{json.dumps(arguments, indent=2)}\n")
        print("STEP 3: Executing Python function...\n")

        tool_result = validate_and_execute_tool(function_name, arguments)

        print("TOOL RESULT:")
        print(f"{json.dumps(tool_result, indent=2)}\n")

        if tool_result.get("found") is False:
            print(
                f"NOTE: Tool lookup status -> {tool_result.get('message', 'Not found')}\n"
            )

        print("STEP 4: Sending tool result back to Gemini...\n")

        function_response_part = genai_types.Part.from_function_response(
            name=function_name,
            response=tool_result,
        )

        candidates = getattr(current_response, "candidates", None)
        if candidates and getattr(candidates[0], "content", None) is not None:
            model_turn_content = candidates[0].content
        else:
            model_turn_content = genai_types.Content(
                role="model",
                parts=[
                    genai_types.Part.from_function_call(
                        name=function_name,
                        args=arguments,
                    )
                ],
            )

        conversation_history.append(model_turn_content)
        conversation_history.append(
            genai_types.Content(
                role="user",
                parts=[function_response_part],
            )
        )

        try:
            current_response = client.models.generate_content(
                model=model,
                contents=conversation_history,
                config=config,
            )
        except Exception as exc:
            raise TicketPilotError(
                f"Gemini API request failed while generating final answer: {exc}"
            ) from exc

    final_text = (getattr(current_response, "text", None) or "").strip()
    if not final_text:
        raise TicketPilotError(
            "Gemini completed the tool call but returned an empty final response."
        )

    print("FINAL GEMINI RESPONSE:")
    print(f"{final_text}\n")
    print("====================================")
    return final_text


def get_sdk_version(genai_module: Any = genai) -> str:
    """Return the installed `google-genai` package version safely."""
    try:
        return importlib.metadata.version("google-genai")
    except importlib.metadata.PackageNotFoundError:
        return str(getattr(genai_module, "__version__", "unknown"))


def categorize_api_error(exc: Exception) -> str:
    """Classify an API exception into a beginner-friendly error category."""
    message = str(exc).lower()
    if any(tok in message for tok in ("401", "403", "api key", "api_key", "unauthenticated", "permission")):
        return "AuthenticationError"
    if any(tok in message for tok in ("404", "not found", "model")):
        return "ModelNotFoundError"
    if any(tok in message for tok in ("429", "quota", "rate limit", "resource exhausted")):
        return "RateLimitOrQuotaError"
    if any(tok in message for tok in ("timeout", "timed out", "connection", "dns", "network")):
        return "NetworkError"
    return type(exc).__name__ or "APIError"


def _sanitize_error_message(message: str, api_key: str) -> str:
    """Ensure the API key never appears in error output."""
    if api_key and api_key in message:
        return message.replace(api_key, "[REDACTED]")
    return message


def verify_gemini_connection(
    client: Any,
    model: str,
    api_key: str = "",
    genai_module: Any = genai,
) -> dict[str, Any]:
    """Send a minimal safe request to verify live Gemini API connectivity."""
    sdk_version = get_sdk_version(genai_module)
    print("========== GEMINI CONNECTION CHECK ==========\n")
    print(f"Model:       {model}")
    print(f"SDK Version: {sdk_version}")

    try:
        response = client.models.generate_content(
            model=model,
            contents="Reply with the single word: OK",
        )
        reply = (getattr(response, "text", None) or "").strip()
        if not reply:
            raise TicketPilotError("Model returned an empty response.")

        print("Status:      SUCCESS")
        print(f"Test Reply:  {reply}")
        print("\n=============================================")
        return {
            "success": True,
            "model": model,
            "sdk_version": sdk_version,
            "reply": reply,
        }
    except Exception as exc:
        category = categorize_api_error(exc)
        safe_detail = _sanitize_error_message(str(exc), api_key)
        print("Status:      FAILED")
        print(f"Error Category: {category}")
        print(f"Details:     {safe_detail}")
        print("\n=============================================")
        return {
            "success": False,
            "model": model,
            "sdk_version": sdk_version,
            "error_category": category,
            "details": safe_detail,
        }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for TicketPilot AI."""
    parser = argparse.ArgumentParser(
        description="TicketPilot AI — Gemini-powered order lookup agent."
    )
    parser.add_argument(
        "query",
        nargs="?",
        help='Question about an order, e.g., "What\'s the status of order A123?"',
    )
    parser.add_argument(
        "--check-connection",
        action="store_true",
        help="Verify local Gemini API configuration and connectivity safely.",
    )
    args = parser.parse_args(argv)
    if not args.check_connection and not args.query:
        parser.error("Provide an order query or use --check-connection.")
    return args


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)

    if genai is None or types is None or load_dotenv is None:
        print(
            "Error: Missing required dependencies (`google-genai`, `python-dotenv`).\n"
            "Install them first with:\n"
            "  pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    try:
        config = load_config()
        client = genai.Client(api_key=config.api_key)
        if args.check_connection:
            result = verify_gemini_connection(
                client=client,
                model=config.model,
                api_key=config.api_key,
                genai_module=genai,
            )
            return 0 if result["success"] else 1

        run_ticketpilot(
            user_query=args.query,
            client=client,
            model=config.model,
            genai_types=types,
        )
        return 0
    except TicketPilotError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        print("====================================", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
