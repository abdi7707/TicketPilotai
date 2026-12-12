"""Secure interactive setup helper for TicketPilot AI's `.env` configuration.

Prompts for the user's Google AI Studio API key using `getpass` so input is
never echoed, never prints or logs the secret, and writes `.env` safely.
"""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path
from typing import Callable

DEFAULT_MODEL = "gemini-3.5-flash-lite"
_PLACEHOLDER_KEYS = {"", "your_api_key_here", "MY_GEMINI_API_KEY"}
_PLACEHOLDER_MODELS = {"", "your_supported_model_name"}


def validate_api_key(raw_key: str) -> tuple[bool, str]:
    """Validate that a supplied Gemini API key is non-empty and plausible.

    Returns:
        A tuple of ``(is_valid, error_message)``. Never includes the key text.
    """
    if not isinstance(raw_key, str):
        return False, "API key must be text."

    cleaned = raw_key.strip()
    if not cleaned:
        return False, "API key cannot be empty."

    if cleaned in _PLACEHOLDER_KEYS:
        return False, "Please enter your real API key, not a placeholder."

    if any(ch.isspace() for ch in cleaned):
        return False, "API key must not contain spaces or whitespace."

    if not cleaned.isascii() or not cleaned.isprintable():
        return False, "API key contains invalid non-ASCII or control characters."

    if len(cleaned) < 20:
        return (
            False,
            "API key looks too short to be a valid Google AI Studio key.",
        )

    return True, ""


def read_env_entries(env_path: Path) -> tuple[list[str], dict[str, str]]:
    """Read existing `.env` lines and key/value pairs while preserving comments."""
    if not env_path.exists():
        return [], {}

    lines = env_path.read_text(encoding="utf-8").splitlines()
    entries: dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        entries[key.strip()] = value.strip().strip('"').strip("'")
    return lines, entries


def build_updated_env_content(
    existing_lines: list[str],
    updates: dict[str, str],
) -> str:
    """Update or append keys in `.env` while preserving unrelated settings."""
    remaining = dict(updates)
    new_lines: list[str] = []

    for line in existing_lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                new_lines.append(f"{key}={remaining.pop(key)}")
                continue
        new_lines.append(line)

    for key, value in remaining.items():
        new_lines.append(f"{key}={value}")

    return "\n".join(new_lines) + "\n"


def write_env_file(env_path: Path, content: str) -> None:
    """Write `.env` securely and restrict permissions where supported."""
    env_path.write_text(content, encoding="utf-8")
    if os.name == "posix":
        os.chmod(env_path, 0o600)


def configure_environment(
    env_path: Path | None = None,
    secret_prompt: Callable[[str], str] = getpass.getpass,
    text_prompt: Callable[[str], str] = input,
) -> int:
    """Interactively configure `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env`."""
    target_env = env_path or (Path(__file__).resolve().parent / ".env")
    existing_lines, existing_entries = read_env_entries(target_env)

    print("========== TICKETPILOT GEMINI SETUP ==========\n")
    print(f"Target configuration file: {target_env.name}")
    print("Your API key input will be hidden and will never be printed.\n")

    existing_key = existing_entries.get("GEMINI_API_KEY", "").strip()
    has_real_key = existing_key not in _PLACEHOLDER_KEYS

    new_api_key: str | None = None
    if has_real_key:
        answer = (
            text_prompt(
                "An existing GEMINI_API_KEY is already set in .env. "
                "Replace it? [y/N]: "
            )
            .strip()
            .lower()
        )
        if answer in {"y", "yes"}:
            new_api_key = _prompt_until_valid_key(secret_prompt)
            if new_api_key is None:
                return 1
        else:
            print("Keeping existing GEMINI_API_KEY.")
            new_api_key = existing_key
    else:
        new_api_key = _prompt_until_valid_key(secret_prompt)
        if new_api_key is None:
            return 1

    existing_model = existing_entries.get("GEMINI_MODEL", "").strip()
    if existing_model and existing_model not in _PLACEHOLDER_MODELS and existing_model != DEFAULT_MODEL:
        choice = (
            text_prompt(
                f"Existing GEMINI_MODEL is '{existing_model}'. "
                f"Press Enter to set '{DEFAULT_MODEL}', or type 'k' to keep existing: "
            )
            .strip()
            .lower()
        )
        selected_model = existing_model if choice == "k" else DEFAULT_MODEL
    else:
        selected_model = DEFAULT_MODEL

    updated_content = build_updated_env_content(
        existing_lines,
        {
            "GEMINI_API_KEY": new_api_key,
            "GEMINI_MODEL": selected_model,
        },
    )
    write_env_file(target_env, updated_content)

    print("\nConfiguration saved safely to .env:")
    print("- GEMINI_API_KEY: [HIDDEN]")
    print(f"- GEMINI_MODEL: {selected_model}")
    print("\nNext step: verify the live connection with:")
    print("  python main.py --check-connection")
    print("==============================================")
    return 0


def _prompt_until_valid_key(
    secret_prompt: Callable[[str], str],
    max_attempts: int = 3,
) -> str | None:
    """Prompt up to `max_attempts` times for a valid non-empty API key."""
    for attempt in range(1, max_attempts + 1):
        try:
            raw_key = secret_prompt(
                "Enter your Google AI Studio GEMINI_API_KEY (hidden): "
            )
        except (EOFError, KeyboardInterrupt):
            print("\nSetup cancelled. No changes were written.", file=sys.stderr)
            return None

        cleaned = raw_key.strip()
        is_valid, error_msg = validate_api_key(cleaned)
        if is_valid:
            return cleaned

        print(
            f"Invalid input ({error_msg}) [Attempt {attempt}/{max_attempts}].",
            file=sys.stderr,
        )

    print("Too many invalid attempts. Setup aborted.", file=sys.stderr)
    return None


if __name__ == "__main__":
    raise SystemExit(configure_environment())
