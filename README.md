# Shop Hours Status Agent

A Python-based agent that answers if a shop is open or closed, and calculates when it will open next (earliest open time) or when it closes.

It supports **AI-powered structured extraction** using the modern `google-genai` SDK and `pydantic` when a `GEMINI_API_KEY` is provided, with a seamless, robust fallback to a regex-based parser.

## 📁 Codebase Structure

* `shop_hours.json`: Database file containing shop hours schedules (e.g., standard shifts, split shifts, over-midnight shifts).
* `scheduler.py`: Logic module to parse hours, check open/closed status, and calculate status change boundaries.
* `agent.py`: Natural language processing and query processor. Supports structured AI extraction or regex pattern matching.
* `test_agent.py`: Automated unit tests covering scheduling math, time extraction, and integrations (including mock AI parsing).
* `requirements.txt`: Python package dependencies (`google-genai`, `pydantic`).

## ⚙️ Setup Instructions

To configure the project and install dependencies:

```bash
# 1. Create a virtual environment
python -m venv .venv

# 2. Activate virtual env and install requirements
# On Windows PowerShell:
.venv\Scripts\pip install -r requirements.txt
```

## 🚀 How to Run

### 1. CLI Query Mode
Pass your natural language question as arguments to `agent.py` using the virtual environment python interpreter:

```bash
# Using Heuristic Regex Parser:
.venv\Scripts\python agent.py "Is Shoe Shop open now?"
.venv\Scripts\python agent.py "weekly hours for Split Cafe"

# Using AI Structured Parser (provide your API Key):
# On Windows PowerShell:
$env:GEMINI_API_KEY="your-api-key-here"
.venv\Scripts\python agent.py "Can you tell me if the bar is open at three in the morning on Sunday?"
```

### 2. Interactive Loop Mode
Run the script without arguments to enter an interactive shell:
```bash
.venv\Scripts\python agent.py
```

### 3. Run Automated Tests
Execute the unit test suite:
```bash
.venv\Scripts\python test_agent.py
```
