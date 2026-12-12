# TicketPilot AI — Gemini-Powered Tool-Calling Agent

> **SkillMe Remote AI Engineer Internship — Week 1**
>
> A beginner-friendly Python CLI agent that demonstrates **manual LLM tool calling** using Google's official `google-genai` SDK and Gemini function declarations.

---

## 1. Project Introduction

**TicketPilot AI** is a command-line customer support agent that answers questions about customer orders (such as `"What's the status of order A123?"`).

Instead of letting a Large Language Model (LLM) guess order statuses from memory, TicketPilot connects Gemini to a local Python function (`lookup_order_status`) backed by a deterministic order dictionary. Every step of the tool-calling loop is printed clearly in the terminal so you can see exactly when Gemini asks for data, when Python runs the function, and how Gemini turns the returned dictionary into a natural-language answer.

---

## 2. What Problem This Demonstrates

LLMs are trained on static text and **do not have live access** to your private database, internal APIs, or real-time order records. Without tools, an LLM asked about `"order A123"` would either refuse to answer or **hallucinate** (invent) a fake shipping date.

### Ordinary LLM Response vs. Tool-Grounded Response

| Aspect | Ordinary LLM Text Response | Tool-Grounded Response (TicketPilot AI) |
| :--- | :--- | :--- |
| **Data Source** | Model weights (general training data) | Real Python function & local/live database |
| **Accuracy on Private Data** | Guesses or hallucinates order details | Strictly grounded in returned JSON/dict |
| **Unknown Order (`Z999`)** | May invent plausible-sounding tracking info | Receives `{"found": false}` and reports it honestly |
| **Auditability** | Black-box text generation | Explicit tool name, arguments, and tool output logged |

---

## 3. How LLM Tool Calling Works

Tool calling (also called **function calling**) does **not** let the LLM run arbitrary code directly. Instead, it works as a structured handshake:

1. **Declare Tools:** Python sends Gemini a schema describing available tools (`lookup_order_status`) and their expected parameters (`order_id`).
2. **Model Requests a Tool:** Gemini reads the user's question and responds with a structured `function_call` request (tool name + JSON arguments) instead of guessing an answer.
3. **Python Validates & Executes:** Your Python code checks the tool name against an explicit allowlist, validates the arguments, and executes `lookup_order_status(order_id=...)`.
4. **Return Tool Output:** Python sends the dictionary result back to Gemini using `types.Part.from_function_response(...)`.
5. **Grounded Final Answer:** Gemini reads the tool result and writes a clear, human-friendly response grounded strictly in those facts.

---

## 4. Architecture and Execution Flow

```mermaid
flowchart TD
    U[User CLI Query] --> M[main.py: Step 1 - Send prompt + tool schema to Gemini]
    M --> G1{Gemini Decides}
    G1 -- Requests lookup_order_status --> V[Validate Tool Name & Arguments]
    V --> T[order_tools.py: lookup_order_status]
    T --> R[Return Structured Dict Result]
    R --> G2[Step 4: Send conversation + function_response to Gemini]
    G2 --> F[Final Natural-Language Answer]
    G1 -- No function call --> E[Report clear message & exit safely]
```

---

## 5. Technology Stack

- **Language:** Python 3.10+
- **LLM SDK:** Google GenAI Python SDK (`google-genai`)
- **Configuration:** `python-dotenv` (`.env` environment variables)
- **Testing:** Python built-in `unittest` (100% offline with mocked API calls)
- **Version Control:** Git & GitHub

---

## 6. Project Folder Structure

```text
ticketpilot-week1/
│
├── main.py                # CLI entry point & manual Gemini tool-calling loop
├── order_tools.py         # 6-order dictionary, lookup_order_status(), tool allowlist
├── configure_gemini.py    # Secure interactive getpass helper to configure .env
├── requirements.txt       # Project dependencies (google-genai, python-dotenv)
├── .env.example           # Safe environment variable template
├── .gitignore             # Excludes .env, virtualenvs, and cache files
├── README.md              # Project documentation
│
├── tests/
│   ├── __init__.py
│   ├── test_orders.py     # Offline unit & mocked integration tests
│   └── test_configure_gemini.py
│
├── tests_live/
│   └── test_live_gemini.py # Separate live Gemini API verification tests
│
└── screenshots/
    └── .gitkeep           # Placeholder for live demo screenshots
```

---

## 7. Google AI Studio API Key Setup

1. Go to [Google AI Studio](https://aistudio.google.com/).
2. Sign in with your Google account and open **Get API key**.
3. Click **Create API key** and copy the generated key.
4. Keep this key private — never paste it into code, screenshots, or Git commits.

---

## 8. Installation Instructions

```bash
# 1. Navigate into the project directory
cd ticketpilot-week1

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## 9. Environment Configuration

Run the interactive setup helper (recommended — hides your key with `getpass` and never echoes it):

```bash
python configure_gemini.py
```

Or copy `.env.example` to `.env` manually and add your credentials:

```bash
cp .env.example .env
```

Edit `.env`:

```env
GEMINI_API_KEY=your_actual_google_ai_studio_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

> **Note:** Make sure `.env` is never committed to Git. It is already listed in `.gitignore`.

---

## 10. How to Run the Application

First verify your live Gemini API connection:

```bash
python main.py --check-connection
```

Then ask about any order via the command line:

```bash
python main.py "What's the status of order A123?"
python main.py "Where is my order B456?"
python main.py "What's the status of order Z999?"
```

---

## 11. Example Interactions

### Known Order (`A123`)

```text
========== TICKETPILOT AI ==========

USER QUESTION:
What's the status of order A123?

STEP 1: Sending request to Gemini...

STEP 2: Gemini requested a function call.

TOOL:
lookup_order_status

ARGUMENTS:
{
  "order_id": "A123"
}

STEP 3: Executing Python function...

TOOL RESULT:
{
  "found": true,
  "order_id": "A123",
  "customer_name": "Maya Lin",
  "product": "Noise-Canceling Wireless Headphones",
  "status": "Shipped",
  "estimated_delivery": "2026-12-15"
}

STEP 4: Sending tool result back to Gemini...

FINAL GEMINI RESPONSE:
Order A123 (Noise-Canceling Wireless Headphones for Maya Lin) is currently Shipped, with an estimated delivery date of 2026-12-15.

====================================
```

### Unknown Order (`Z999`)

```text
========== TICKETPILOT AI ==========

USER QUESTION:
What's the status of order Z999?

STEP 1: Sending request to Gemini...

STEP 2: Gemini requested a function call.

TOOL:
lookup_order_status

ARGUMENTS:
{
  "order_id": "Z999"
}

STEP 3: Executing Python function...

TOOL RESULT:
{
  "found": false,
  "order_id": "Z999",
  "message": "Order not found"
}

NOTE: Order lookup status -> Order not found

STEP 4: Sending tool result back to Gemini...

FINAL GEMINI RESPONSE:
I checked our order records, and order Z999 was not found. Please double-check the order ID and try again.

====================================
```

---

## 12. How to Run Offline & Live Tests

Run the entire offline `unittest` suite without an API key or internet connection:

```bash
python -m unittest discover -s tests -v
```

Once `.env` is configured locally with a real API key, run the separate live Gemini integration tests:

```bash
python -m unittest discover -s tests_live -v
```

The offline test suite verifies:
- `ORDERS` contains exactly 6 orders with required fields.
- `A123` returns the correct order and `"Shipped"` status.
- Unknown orders (`Z999`) return `found: False`.
- Empty, whitespace, punctuation, and non-string order IDs are handled safely.
- Unknown tool names, invalid arguments, missing API keys, and missing function calls raise clear errors.
- Mocked end-to-end Gemini tool-calling flows pass for both known and unknown orders.
- `configure_gemini.py` validates input, hides secrets, asks before replacing existing keys, and preserves unrelated `.env` entries.

---

## 13. Security Precautions

- **No hardcoded secrets:** Keys are loaded strictly from `.env` via `python-dotenv`.
- **Tool allowlist:** `main.py` checks `ALLOWED_TOOLS` before executing any function; it never runs `eval`, `exec`, or dynamic imports on model output.
- **Argument validation:** Only expected string `order_id` arguments are accepted.
- **If a secret is accidentally committed:**
  1. **Revoke/rotate the exposed key immediately** in Google AI Studio.
  2. Remove `.env` from Git tracking (`git rm --cached .env`), verify `.gitignore`, and rewrite history if pushed (e.g., `git filter-repo --path .env --invert-paths` followed by a force push).

---

## 14. Limitations & Future Improvements

- **Single tool-call cycle:** Currently executes one tool-call round-trip per query; can be extended with a bounded multi-turn loop for multi-order or multi-tool queries.
- **In-memory data:** Uses a hardcoded 6-order Python dictionary; can be swapped for SQLite, PostgreSQL, or a real order API in `order_tools.py`.
- **Interactive mode:** Can be expanded into a continuous chat loop or FastAPI/Streamlit interface.
