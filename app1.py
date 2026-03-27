import os
import json
import numpy as np
import pandas as pd
from flask import Flask, render_template, request, redirect, session, jsonify, Response
from user_db import create_table, get_user, create_user, get_user_profile, update_user_profile, change_password
from llm_helper import (
    is_ollama_available, generate_ai_insight, generate_prediction_analysis,
    generate_demo_steps, ask_about_data,
    stream_ollama, build_insight_prompt, build_prediction_prompt,
    build_demo_prompt, build_ask_prompt,
)

app = Flask(__name__)
create_table()
app.secret_key = "secret123"

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {"csv", "xlsx", "xls"}

# ---------------------------------------------------------------------------
# In-memory store: username -> { analysis, predictions, chart_data, kpis }
# ---------------------------------------------------------------------------
user_data_store = {}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


# =====================================================================
# ANALYSIS  +  PREDICTION  HELPERS
# =====================================================================

def clean_dataframe(df):
    """Remove duplicate rows and strip whitespace from string columns."""
    before = len(df)
    df = df.drop_duplicates()
    after = len(df)
    duplicates_removed = before - after

    # Strip whitespace from object columns
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].str.strip()

    return df, duplicates_removed


def linear_regression_predict(x, y, future_steps=3):
    """Simple linear regression using numpy (no sklearn needed).
    Returns slope, intercept, r_squared, and predicted values for future steps.
    """
    x_arr = np.arange(len(x), dtype=float)
    y_arr = np.array(y, dtype=float)

    # Remove NaN
    mask = ~np.isnan(y_arr)
    x_arr = x_arr[mask]
    y_arr = y_arr[mask]

    if len(x_arr) < 2:
        return {"slope": 0, "intercept": 0, "r_squared": 0,
                "predictions": [0] * future_steps, "trend": "flat"}

    n = len(x_arr)
    sum_x = np.sum(x_arr)
    sum_y = np.sum(y_arr)
    sum_xy = np.sum(x_arr * y_arr)
    sum_x2 = np.sum(x_arr ** 2)

    denom = n * sum_x2 - sum_x ** 2
    if denom == 0:
        slope = 0
        intercept = np.mean(y_arr)
    else:
        slope = (n * sum_xy - sum_x * sum_y) / denom
        intercept = (sum_y - slope * sum_x) / n

    # R-squared
    y_pred = slope * x_arr + intercept
    ss_res = np.sum((y_arr - y_pred) ** 2)
    ss_tot = np.sum((y_arr - np.mean(y_arr)) ** 2)
    r_squared = 1 - (ss_res / ss_tot) if ss_tot != 0 else 0

    # Future predictions
    future_x = np.arange(len(x), len(x) + future_steps, dtype=float)
    predictions = (slope * future_x + intercept).tolist()

    trend = "up" if slope > 0.01 else ("down" if slope < -0.01 else "flat")

    return {
        "slope": round(float(slope), 4),
        "intercept": round(float(intercept), 4),
        "r_squared": round(float(r_squared), 4),
        "predictions": [round(p, 2) for p in predictions],
        "trend": trend
    }


def moving_average(values, window=3):
    """Simple moving average."""
    values = [v for v in values if not (isinstance(v, float) and np.isnan(v))]
    if len(values) < window:
        return values
    result = []
    for i in range(len(values) - window + 1):
        result.append(round(sum(values[i:i + window]) / window, 2))
    return result


def generate_insight(kpis, predictions):
    """Generate a simple AI-style insight based on the data."""
    insights = []

    if not kpis or all(v == 0 for v in kpis.values()):
        return "No data uploaded yet. Upload a data file to get AI-powered insights and predictions."

    # Find best and worst performing columns
    if predictions:
        for col, pred in predictions.items():
            if pred["trend"] == "up":
                insights.append(f"'{col}' shows an upward trend (slope: {pred['slope']}).")
            elif pred["trend"] == "down":
                insights.append(f"'{col}' shows a declining trend — consider investigating.")
            if pred["r_squared"] > 0.8:
                insights.append(f"'{col}' has a strong linear pattern (R²={pred['r_squared']}).")

    # Summarise KPIs
    max_col = max(kpis, key=kpis.get) if kpis else None
    if max_col:
        insights.append(f"Highest metric: '{max_col}' at {kpis[max_col]:,.2f}.")

    if not insights:
        insights.append("Data is relatively stable with no strong trends detected.")

    return " ".join(insights[:4])  # Limit to 4 sentences


def analyze_and_predict(df, filename):
    """Full pipeline: clean → analyse → predict → build chart data + KPIs."""
    # 1. Clean
    df, duplicates_removed = clean_dataframe(df)

    # 2. Basic analysis
    analysis = {}
    analysis["filename"] = filename
    analysis["rows"] = len(df)
    analysis["columns"] = len(df.columns)
    analysis["column_names"] = list(df.columns)
    analysis["duplicates_removed"] = duplicates_removed
    analysis["preview"] = df.head(10).to_html(
        classes="table table-striped table-bordered", index=False)

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    analysis["numeric_columns"] = numeric_cols

    if numeric_cols:
        stats = df[numeric_cols].describe().round(2)
        analysis["stats"] = stats.to_html(
            classes="table table-striped table-bordered")
    else:
        analysis["stats"] = None

    missing = df.isnull().sum()
    missing = missing[missing > 0]
    analysis["missing"] = missing.to_dict() if not missing.empty else None
    analysis["dtypes"] = df.dtypes.astype(str).to_dict()

    # 3. KPIs — aggregate numeric columns (sum for totals, mean for rates)
    kpis = {}
    for col in numeric_cols:
        col_sum = float(df[col].sum())
        col_mean = float(df[col].mean())
        kpis[col] = round(col_sum, 2)

    # 4. Predictions (linear regression on each numeric column)
    predictions = {}
    for col in numeric_cols:
        values = df[col].tolist()
        pred = linear_regression_predict(values, values, future_steps=3)
        predictions[col] = pred

    # 5. Chart data — use first numeric column as "primary" metric for trend chart
    chart_data = {"labels": [], "datasets": [], "prediction_labels": [],
                  "prediction_datasets": []}

    if numeric_cols:
        primary_col = numeric_cols[0]
        values = df[primary_col].dropna().tolist()

        # Labels: row indices or first non-numeric column if available
        non_numeric = df.select_dtypes(exclude="number").columns.tolist()
        if non_numeric:
            labels = df[non_numeric[0]].astype(str).tolist()[:len(values)]
        else:
            labels = [f"Row {i+1}" for i in range(len(values))]

        chart_data["labels"] = labels
        chart_data["datasets"].append({
            "label": primary_col,
            "data": [round(v, 2) for v in values]
        })

        # Prediction extension
        pred = predictions.get(primary_col, {})
        pred_values = pred.get("predictions", [])
        pred_labels = [f"Pred {i+1}" for i in range(len(pred_values))]
        chart_data["prediction_labels"] = labels + pred_labels
        chart_data["prediction_datasets"].append({
            "label": f"{primary_col} (actual + predicted)",
            "actual": [round(v, 2) for v in values],
            "predicted": pred_values
        })

        # Add additional numeric cols for bar comparison (up to 4)
        for col in numeric_cols[1:4]:
            col_values = df[col].dropna().tolist()
            chart_data["datasets"].append({
                "label": col,
                "data": [round(v, 2) for v in col_values]
            })

    # 6. Column-wise distribution for pie/doughnut (top column sums)
    col_sums = {}
    for col in numeric_cols[:6]:
        col_sums[col] = round(float(df[col].sum()), 2)

    # 7. KPI detail rows for table
    kpi_details = []
    for col in numeric_cols:
        pred = predictions.get(col, {})
        total = kpis.get(col, 0)
        avg = round(float(df[col].mean()), 2) if len(df) > 0 else 0
        trend = pred.get("trend", "flat")
        next_pred = pred.get("predictions", [0])[0] if pred.get("predictions") else 0

        # Status logic
        if trend == "up":
            status = "On Track"
        elif trend == "down":
            status = "Declining"
        else:
            status = "Stable"

        kpi_details.append({
            "name": col,
            "total": total,
            "average": avg,
            "trend": trend,
            "status": status,
            "next_prediction": next_pred,
            "r_squared": pred.get("r_squared", 0)
        })

    insight = generate_insight(kpis, predictions)

    return {
        "analysis": analysis,
        "kpis": kpis,
        "predictions": predictions,
        "chart_data": chart_data,
        "col_sums": col_sums,
        "kpi_details": kpi_details,
        "insight": insight
    }


def get_empty_data():
    """Return an empty/zero data structure when no file has been uploaded."""
    return {
        "analysis": None,
        "kpis": {},
        "predictions": {},
        "chart_data": {
            "labels": ["No Data"],
            "datasets": [{"label": "No Data", "data": [0]}],
            "prediction_labels": ["No Data"],
            "prediction_datasets": [{"label": "No Data", "actual": [0], "predicted": [0]}]
        },
        "col_sums": {},
        "kpi_details": [],
        "insight": "No data uploaded yet. Go to Data Input to upload a file and get AI-powered predictions."
    }


def get_user_data(username):
    """Get stored data for a user, or empty defaults."""
    return user_data_store.get(username, get_empty_data())


# =====================================================================
# AUTHENTICATION ROUTES
# =====================================================================

@app.route("/", methods=["GET"])
def home():
    return redirect("/login")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        user = get_user(username, password)
        if user:
            session["user"] = username
            return redirect("/dashboard")
        else:
            return render_template("login.html", error="Invalid username or password")
    return render_template("login.html", error=None)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        create_user(username, password)
        return redirect("/login")
    return render_template("register.html")


@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect("/login")


# =====================================================================
# APPLICATION PAGES
# =====================================================================

@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/login")
    ud = get_user_data(session["user"])
    return render_template("dashboard.html",
                           kpis=ud["kpis"],
                           chart_data=ud["chart_data"],
                           insight=ud["insight"],
                           kpi_details=ud["kpi_details"],
                           has_data=bool(ud["kpis"]))


@app.route("/kpi")
def kpi():
    if "user" not in session:
        return redirect("/login")
    ud = get_user_data(session["user"])
    return render_template("kpi.html",
                           kpis=ud["kpis"],
                           chart_data=ud["chart_data"],
                           col_sums=ud["col_sums"],
                           kpi_details=ud["kpi_details"],
                           predictions=ud["predictions"],
                           has_data=bool(ud["kpis"]))


@app.route("/ai-insights")
def ai_insights():
    if "user" not in session:
        return redirect("/login")
    ud = get_user_data(session["user"])
    return render_template("ai_insights.html",
                           basic_insight=ud["insight"],
                           has_data=bool(ud["kpis"]))


@app.route("/setting", methods=["GET", "POST"])
def setting():
    if "user" not in session:
        return redirect("/login")

    username = session["user"]
    message = None
    error = None
    pw_message = None
    pw_error = None

    if request.method == "POST":
        action = request.form.get("action", "profile")

        if action == "profile":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip()
            role = request.form.get("role", "").strip()
            org = request.form.get("org", "").strip()
            update_user_profile(username, name, email, role, org)
            message = "Profile updated successfully."

        elif action == "password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")
            if not current_pw or not new_pw:
                pw_error = "Please fill in all password fields."
            elif new_pw != confirm_pw:
                pw_error = "New passwords do not match."
            elif len(new_pw) < 4:
                pw_error = "New password must be at least 4 characters."
            else:
                success = change_password(username, current_pw, new_pw)
                if success:
                    pw_message = "Password changed successfully."
                else:
                    pw_error = "Current password is incorrect."

    profile = get_user_profile(username)
    user = profile if profile else {
        "name": username,
        "email": "",
        "role": "",
        "org": "",
        "created_at": ""
    }

    return render_template("setting.html", user=user,
                           message=message, error=error,
                           pw_message=pw_message, pw_error=pw_error)


@app.route("/data-input", methods=["GET", "POST"])
def data_input():
    if "user" not in session:
        return redirect("/login")

    analysis = None
    error = None
    result = None

    if request.method == "POST":
        df = None
        filename = ""

        # --- File Upload ---
        if "file" in request.files and request.files["file"].filename != "":
            file = request.files["file"]
            if not allowed_file(file.filename):
                error = "Unsupported file type. Please upload a .csv, .xlsx, or .xls file."
            else:
                try:
                    filename = file.filename
                    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
                    file.save(filepath)

                    ext = filename.rsplit(".", 1)[1].lower()
                    if ext == "csv":
                        df = pd.read_csv(filepath)
                    else:
                        df = pd.read_excel(filepath)
                except Exception as e:
                    error = f"Error reading file: {str(e)}"

        # --- Manual Text Input ---
        elif request.form.get("manual_data"):
            try:
                raw = request.form["manual_data"]
                pairs = [p.strip() for p in raw.split(",")]
                parsed = {}
                for pair in pairs:
                    key, val = pair.split("=")
                    try:
                        parsed[key.strip()] = float(val.strip())
                    except ValueError:
                        parsed[key.strip()] = val.strip()
                df = pd.DataFrame([parsed])
                filename = "Manual Entry"
            except Exception as e:
                error = f"Error parsing manual data: {str(e)}"
        else:
            error = "No file selected and no manual data entered."

        # --- Process if we got a valid DataFrame ---
        if df is not None and error is None:
            result = analyze_and_predict(df, filename)
            analysis = result["analysis"]

            # Store for this user so dashboard / KPI can use it
            user_data_store[session["user"]] = result

    return render_template("data_input.html", analysis=analysis, error=error)


# =====================================================================
# AI / LLM  API  ROUTES
# =====================================================================

@app.route("/api/ai-insight")
def api_ai_insight():
    if "user" not in session:
        return jsonify({"error": "Not logged in"}), 401
    mode = request.args.get("mode", "simple")
    if mode not in ("simple", "elaborate"):
        mode = "simple"
    ud = get_user_data(session["user"])
    if not ud["kpis"]:
        return jsonify({"insight": "No data uploaded yet. Upload a file first to get AI insights."})
    if not is_ollama_available():
        return jsonify({"insight": None, "fallback": ud["insight"],
                        "error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    result = generate_ai_insight(ud["kpis"], ud["predictions"], ud["kpi_details"], mode=mode)
    if result:
        return jsonify({"insight": result})
    return jsonify({"insight": None, "fallback": ud["insight"],
                    "error": "LLM did not return a response."})


@app.route("/api/prediction-analysis")
def api_prediction_analysis():
    if "user" not in session:
        return jsonify({"error": "Not logged in"}), 401
    ud = get_user_data(session["user"])
    if not ud["predictions"]:
        return jsonify({"analysis": "No predictions available. Upload data first."})
    if not is_ollama_available():
        return jsonify({"analysis": None,
                        "error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    result = generate_prediction_analysis(ud["kpis"], ud["predictions"], ud["kpi_details"])
    return jsonify({"analysis": result or "Could not generate prediction analysis."})


@app.route("/api/demo-guide")
def api_demo_guide():
    if not is_ollama_available():
        return jsonify({"guide": None,
                        "error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    result = generate_demo_steps()
    return jsonify({"guide": result or "Could not generate demo guide."})


@app.route("/api/ask", methods=["POST"])
def api_ask():
    if "user" not in session:
        return jsonify({"error": "Not logged in"}), 401
    question = request.json.get("question", "").strip() if request.is_json else ""
    if not question:
        return jsonify({"answer": "Please enter a question."})
    ud = get_user_data(session["user"])
    if not is_ollama_available():
        return jsonify({"answer": None,
                        "error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    result = ask_about_data(question, ud["kpis"], ud["predictions"], ud["kpi_details"])
    return jsonify({"answer": result})


# =====================================================================
# SSE  STREAMING  ENDPOINTS
# =====================================================================

def _sse_stream(prompt, max_tokens):
    """Yield SSE `data:` lines with JSON-encoded tokens."""
    for token in stream_ollama(prompt, max_tokens):
        yield f"data: {json.dumps({'token': token})}\n\n"
    yield f"data: {json.dumps({'done': True})}\n\n"


@app.route("/api/stream/ai-insight")
def api_stream_ai_insight():
    if "user" not in session:
        return jsonify({"error": "Not logged in"}), 401
    mode = request.args.get("mode", "simple")
    if mode not in ("simple", "elaborate"):
        mode = "simple"
    ud = get_user_data(session["user"])
    if not ud["kpis"]:
        return jsonify({"error": "No data uploaded yet."})
    if not is_ollama_available():
        return jsonify({"error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    prompt, max_tokens = build_insight_prompt(ud["kpis"], ud["predictions"], ud["kpi_details"], mode)
    return Response(_sse_stream(prompt, max_tokens), mimetype="text/event-stream")


@app.route("/api/stream/prediction-analysis")
def api_stream_prediction():
    if "user" not in session:
        return jsonify({"error": "Not logged in"}), 401
    ud = get_user_data(session["user"])
    if not ud["predictions"]:
        return jsonify({"error": "No predictions available."})
    if not is_ollama_available():
        return jsonify({"error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    prompt, max_tokens = build_prediction_prompt(ud["kpis"], ud["predictions"], ud["kpi_details"])
    return Response(_sse_stream(prompt, max_tokens), mimetype="text/event-stream")


@app.route("/api/stream/demo-guide")
def api_stream_demo_guide():
    if not is_ollama_available():
        return jsonify({"error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    prompt, max_tokens = build_demo_prompt()
    return Response(_sse_stream(prompt, max_tokens), mimetype="text/event-stream")


@app.route("/api/stream/ask", methods=["POST"])
def api_stream_ask():
    if "user" not in session:
        return jsonify({"error": "Not logged in"}), 401
    question = request.json.get("question", "").strip() if request.is_json else ""
    if not question:
        return jsonify({"error": "Please enter a question."})
    ud = get_user_data(session["user"])
    if not ud["kpis"]:
        return jsonify({"error": "No data uploaded yet."})
    if not is_ollama_available():
        return jsonify({"error": "Ollama is not running. Start it with: ollama run gemma3:270m"})
    prompt, max_tokens = build_ask_prompt(question, ud["kpis"], ud["predictions"], ud["kpi_details"])
    return Response(_sse_stream(prompt, max_tokens), mimetype="text/event-stream")


@app.route("/api/ollama-status")
def api_ollama_status():
    available = is_ollama_available()
    return jsonify({"available": available})


# =====================================================================
# RUN APP
# =====================================================================

if __name__ == "__main__":
    app.run(debug=True)
