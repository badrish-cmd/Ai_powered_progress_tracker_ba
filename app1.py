from flask import Flask, render_template, request, redirect, session
from user_db import get_user, create_user   # from your db.py

app = Flask(__name__)
app.secret_key = "secret123"

# Dummy analytics data (enough for Review-II)
data = {
    "revenue": 750000,
    "sales": 320,
    "growth": 12,
    "conversion": 4.8,
    "insight": "Growth opportunity detected due to increased weekend sales."
}

# -------------------------
# AUTHENTICATION ROUTES
# -------------------------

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
            return redirect("/data-input")

        else:
            return "Invalid username or password"

    return render_template("login.html")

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

# -------------------------
# APPLICATION PAGES
# -------------------------

@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/login")
    return render_template("dashboard.html", data=data)

@app.route("/kpi")
def kpi():
    if "user" not in session:
        return redirect("/login")
    return render_template("kpi.html", data=data)

@app.route("/setting", methods=["GET", "POST"])
def setting():
    if "user" not in session:
        return redirect("/login")

    # Dummy user data (Review-II)
    user = {
        "name": "Alex Rivers",
        "email": "alex@example.com",
        "role": "Manager",
        "org": "Rivers & Co."
    }

    if request.method == "POST":
        # For Review-II, we do not save to DB
        # Just redirect back to setting page
        return render_template("setting.html", user=user)

    # GET request
    return render_template("setting.html", user=user)

@app.route("/data-input", methods=["GET", "POST"])
def data_input():
    if "user" not in session:
        return redirect("/login")

    if request.method == "POST":
        # For Review-II: just dummy handling
        return redirect("/dashboard")

    return render_template("data_input.html")


    # (Optional) handle POST update
    if request.method == "POST":
        # update logic can be added later
        pass

    return render_template("setting.html", user=user)

# -------------------------
# RUN APP
# -------------------------

if __name__ == "__main__":
    app.run(debug=True)
