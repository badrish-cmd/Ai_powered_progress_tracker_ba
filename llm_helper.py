import requests
import json

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "gemma3:270m"


def _ask_ollama(prompt, max_tokens=1024, timeout=180):
    """Send a prompt to the local Ollama server and return the full response text."""
    for attempt in range(2):
        try:
            resp = requests.post(
                OLLAMA_URL,
                json={
                    "model": MODEL_NAME,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"num_predict": max_tokens, "temperature": 0.7},
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            text = resp.json().get("response", "").strip()
            if text:
                return text
            # Empty response — retry once
            if attempt == 0:
                continue
            return None
        except requests.ConnectionError:
            return None
        except requests.Timeout:
            if attempt == 0:
                continue
            return None
        except Exception:
            return None
    return None


def _stream_ollama(prompt, max_tokens=1024, timeout=180):
    """Generator that yields text chunks from Ollama streaming API."""
    try:
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "prompt": prompt,
                "stream": True,
                "options": {"num_predict": max_tokens, "temperature": 0.7},
            },
            timeout=timeout,
            stream=True,
        )
        resp.raise_for_status()
        for line in resp.iter_lines():
            if line:
                data = json.loads(line)
                token = data.get("response", "")
                if token:
                    yield token
                if data.get("done", False):
                    break
    except Exception:
        return


def is_ollama_available():
    """Check whether the Ollama server is reachable and the model is loaded."""
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=5)
        r.raise_for_status()
        models = [m.get("name", "") for m in r.json().get("models", [])]
        return any(MODEL_NAME.split(":")[0] in m for m in models)
    except Exception:
        return False


# ------------------------------------------------------------------
# 1.  DASHBOARD  INSIGHT  (simple + elaborate)
# ------------------------------------------------------------------

def generate_ai_insight(kpis, predictions, kpi_details, mode="simple"):
    """
    Generate a natural-language insight about the dashboard data.
    mode = 'simple'    → 3-4 sentence summary
    mode = 'elaborate' → detailed paragraph with recommendations
    """
    if not kpis:
        return None

    data_summary = _build_data_summary(kpis, predictions, kpi_details)

    if mode == "simple":
        prompt = (
            "You are a business analytics assistant. Based on the following KPI data, "
            "give a SHORT 3-4 sentence insight about business performance. "
            "Mention the strongest and weakest metrics and the overall trend. "
            "Be concise and professional.\n\n"
            f"DATA:\n{data_summary}"
        )
        return _ask_ollama(prompt, max_tokens=300, timeout=60)
    else:
        prompt = (
            "You are a senior business analyst. Analyze this business data in detail.\n\n"
            "Write 2-3 paragraphs covering:\n"
            "- Overall business health and performance\n"
            "- Key strengths and areas of concern\n"
            "- Actionable recommendations based on the trends\n"
            "- What predictions suggest about future performance\n\n"
            "Be professional, specific with numbers, and data-driven.\n\n"
            f"DATA:\n{data_summary}"
        )
        return _ask_ollama(prompt, max_tokens=600, timeout=90)


# ------------------------------------------------------------------
# 2.  GROWTH / LOSS  PREDICTION  ANALYSIS
# ------------------------------------------------------------------

def generate_prediction_analysis(kpis, predictions, kpi_details):
    """
    Ask the LLM to interpret the numeric predictions and explain
    future growth or potential losses in plain language.
    """
    if not predictions:
        return None

    data_summary = _build_data_summary(kpis, predictions, kpi_details)

    prompt = (
        "You are a financial forecasting expert. Based on the following data with "
        "linear-regression predictions for each metric, provide:\n"
        "1. Which metrics are predicted to GROW and by how much\n"
        "2. Which metrics may DECLINE and the risk level\n"
        "3. An overall growth-vs-loss outlook\n"
        "4. 2-3 recommendations to improve outcomes\n"
        "Be specific with numbers from the data. Use bullet points for clarity.\n\n"
        f"DATA:\n{data_summary}"
    )

    return _ask_ollama(prompt, max_tokens=600, timeout=90)


# ------------------------------------------------------------------
# 3.  APP  DEMO / HELP  GUIDE
# ------------------------------------------------------------------

def generate_demo_steps():
    """Return step-by-step instructions on how to use the web app."""
    prompt = (
        "You are a helpful assistant for a web application called 'Predictify — AI Progress Tracker'. "
        "The app has these pages:\n"
        "1. **Login / Register** — Create an account or sign in\n"
        "2. **Dashboard** — Shows KPI cards, trend chart with predictions, AI insight, and a predictions table\n"
        "3. **Data Input** — Upload a CSV/XLSX file or enter key=value pairs manually. "
        "The data is cleaned, analyzed, and predictions are generated using linear regression.\n"
        "4. **KPI Review** — Detailed bar chart, doughnut distribution, and a full metrics table with R² and status\n"
        "5. **Settings** — Update profile info (name, email, role, org) and change password\n\n"
        "Write a clear, friendly, step-by-step DEMO GUIDE (numbered steps) explaining how a new user "
        "should use this app from registration to viewing insights. Include tips for each page. "
        "Keep it under 15 steps."
    )

    return _ask_ollama(prompt, max_tokens=1024)


# ------------------------------------------------------------------
# 4.  CUSTOM  QUESTION  (chat with data)
# ------------------------------------------------------------------

def ask_about_data(question, kpis, predictions, kpi_details):
    """Let the user ask a free-form question about their data."""
    if not kpis:
        return "No data available. Please upload a file first."

    data_summary = _build_data_summary(kpis, predictions, kpi_details)

    prompt = (
        "You are a data analyst assistant. The user has uploaded business data. "
        "Answer their question based ONLY on the data provided below. "
        "Be concise and helpful.\n\n"
        f"DATA:\n{data_summary}\n\n"
        f"USER QUESTION: {question}"
    )

    result = _ask_ollama(prompt, max_tokens=800)
    return result if result else "Sorry, I couldn't generate a response. Make sure Ollama is running."


# ------------------------------------------------------------------
# STREAMING  VARIANTS  (yield text chunks for SSE)
# ------------------------------------------------------------------

def build_insight_prompt(kpis, predictions, kpi_details, mode="simple"):
    """Return (prompt, max_tokens) for an insight request."""
    data_summary = _build_data_summary(kpis, predictions, kpi_details)
    if mode == "simple":
        prompt = (
            "You are a business analytics assistant. Based on the following KPI data, "
            "give a SHORT 3-4 sentence insight about business performance. "
            "Mention the strongest and weakest metrics and the overall trend. "
            "Be concise and professional.\n\n"
            f"DATA:\n{data_summary}"
        )
        return prompt, 300
    prompt = (
        "You are a senior business analyst. Analyze this business data in detail.\n\n"
        "Write 2-3 paragraphs covering:\n"
        "- Overall business health and performance\n"
        "- Key strengths and areas of concern\n"
        "- Actionable recommendations based on the trends\n"
        "- What predictions suggest about future performance\n\n"
        "Be professional, specific with numbers, and data-driven.\n\n"
        f"DATA:\n{data_summary}"
    )
    return prompt, 600


def build_prediction_prompt(kpis, predictions, kpi_details):
    """Return (prompt, max_tokens) for a prediction analysis request."""
    data_summary = _build_data_summary(kpis, predictions, kpi_details)
    prompt = (
        "You are a financial forecasting expert. Based on the following data with "
        "linear-regression predictions for each metric, provide:\n"
        "1. Which metrics are predicted to GROW and by how much\n"
        "2. Which metrics may DECLINE and the risk level\n"
        "3. An overall growth-vs-loss outlook\n"
        "4. 2-3 recommendations to improve outcomes\n"
        "Be specific with numbers from the data. Use bullet points for clarity.\n\n"
        f"DATA:\n{data_summary}"
    )
    return prompt, 600


def build_demo_prompt():
    """Return (prompt, max_tokens) for the demo guide."""
    prompt = (
        "You are a helpful assistant for a web application called 'Predictify — AI Progress Tracker'. "
        "The app has these pages:\n"
        "1. **Login / Register** — Create an account or sign in\n"
        "2. **Dashboard** — Shows KPI cards, trend chart with predictions, AI insight, and a predictions table\n"
        "3. **Data Input** — Upload a CSV/XLSX file or enter key=value pairs manually. "
        "The data is cleaned, analyzed, and predictions are generated using linear regression.\n"
        "4. **KPI Review** — Detailed bar chart, doughnut distribution, and a full metrics table with R² and status\n"
        "5. **Settings** — Update profile info (name, email, role, org) and change password\n\n"
        "Write a clear, friendly, step-by-step DEMO GUIDE (numbered steps) explaining how a new user "
        "should use this app from registration to viewing insights. Include tips for each page. "
        "Keep it under 15 steps."
    )
    return prompt, 1024


def build_ask_prompt(question, kpis, predictions, kpi_details):
    """Return (prompt, max_tokens) for a free-form question."""
    data_summary = _build_data_summary(kpis, predictions, kpi_details)
    prompt = (
        "You are a data analyst assistant. The user has uploaded business data. "
        "Answer their question based ONLY on the data provided below. "
        "Be concise and helpful.\n\n"
        f"DATA:\n{data_summary}\n\n"
        f"USER QUESTION: {question}"
    )
    return prompt, 800


def stream_ollama(prompt, max_tokens=1024, timeout=180):
    """Public streaming generator — yields text token strings."""
    yield from _stream_ollama(prompt, max_tokens, timeout)


# ------------------------------------------------------------------
# HELPER — build a text summary of the data for the prompt
# ------------------------------------------------------------------

def _build_data_summary(kpis, predictions, kpi_details, max_metrics=10):
    lines = []

    if kpi_details:
        details = kpi_details[:max_metrics]
        lines.append(f"KPI METRICS ({len(details)} of {len(kpi_details)}):")
        for d in details:
            pred = predictions.get(d["name"], {})
            next_vals = pred.get("predictions", [])
            lines.append(
                f"  - {d['name']}: Total={d['total']:,.2f}, Avg={d['average']:,.2f}, "
                f"Trend={d['trend']}, R²={d.get('r_squared', 0)}, "
                f"Next predicted={next_vals}"
            )
    elif kpis:
        items = list(kpis.items())[:max_metrics]
        lines.append("KPI TOTALS:")
        for k, v in items:
            lines.append(f"  - {k}: {v:,.2f}")

    return "\n".join(lines)
