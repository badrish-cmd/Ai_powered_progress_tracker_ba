# Ai Powered Progress Tracker BA

## Setup Instructions for Personal Laptop

Follow these steps to run the project on your personal laptop:

### 1. Clone the Repository

```
git clone https://github.com/badrish-cmd/Ai_powered_progress_tracker_ba.git
cd Ai_powered_progress_tracker_ba
```

### 2. Set Up Python Environment
- Make sure you have Python 3.8 or higher installed.
- (Optional but recommended) Create a virtual environment:

```
python -m venv venv
# On Windows:
venv\Scripts\activate
# On Mac/Linux:
source venv/bin/activate
```

### 3. Install Dependencies

```
pip install -r requirements.txt
```

### 4. (Optional) Download or Copy Data Files
- Place your data files (e.g., CSVs) in the `uploads/` folder if needed.

### 5. Run the Application

```
python app1.py
```

- The app will start on `http://127.0.0.1:5000/` by default.

### 6. (Optional) Ollama LLM Setup
- If you want to use the AI features, you need to have [Ollama](https://ollama.com/) running locally with the `gemma3:270m` model.
- Download and start Ollama, then pull the model:

```
ollama pull gemma3:270m
ollama serve
```

- If Ollama is not running, AI features will be disabled.

### 7. Notes
- The file `users.db` is not tracked by git for security. A new one will be created automatically on first run.
- Do **not** commit `users.db` or any sensitive data.
- For any issues, check the code comments or open an issue on GitHub.

---

**Enjoy your AI-powered progress tracker!**
