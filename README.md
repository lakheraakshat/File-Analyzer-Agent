# File Analyzer Agent

A Streamlit web application for uploading, managing, and interacting with files using a LangChain + Groq agent (`read_file` and `write_file` tools).

## Features

- **File Storage & Selection (`main.py`):**
  - Upload one or more files into the `uploads/` folder.
  - Browse, search/filter, select, preview, download, and delete previously uploaded files.
  - Maintain separate prompt/response chat history per selected file.
- **Agent Orchestration (`agent.py`):**
  - Connects the Streamlit UI (`run_agent`) to a LangChain agent backed by `ChatGroq` (`openai/gpt-oss-120b`) and conversation history.
- **Sandboxed File Tools (`tools.py`, `utils.py`):**
  - `read_file`: Reads plain text files (UTF-8) and extracts page-by-page text from `.pdf` files via `pypdf`.
  - `write_file`: Creates `.txt`, `.md`, `.csv`, `.json`, and styled `.pdf` files (via `reportlab` with dynamic page sizes such as `A4`, `LETTER`, `LEGAL`, and `A4 landscape`).
  - Enforces path resolution strictly inside `uploads/`.

## Project Structure

```text
.
├── main.py            # Streamlit UI (upload, file list, preview, per-file chat)
├── agent.py           # LangChain + Groq agent entrypoint (run_agent)
├── tools.py           # LangChain @tool definitions (read_file, write_file)
├── utils.py           # Path sandboxing, page size resolution, PDF escaping helpers
├── requirements.txt   # Python dependencies
├── uploads/           # Uploaded and agent-generated files (contents gitignored)
│   └── .gitkeep
├── evals/             # Offline & live evaluation suite
│   ├── dataset.json
│   └── run_evals.py
└── .env               # Local environment variables (GROQ_API_KEY, gitignored)
```

## Setup

1. **Create and activate a Python 3.12 virtual environment:**
   ```powershell
   uv venv --python 3.12
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies** (use `--link-mode=copy` if the project lives inside OneDrive):
   ```powershell
   uv pip install --link-mode=copy -r requirements.txt
   ```

3. **Configure environment variables** in `.env`:
   ```env
   GROQ_API_KEY="your_groq_api_key"
   ```

## Running the App

```powershell
streamlit run main.py
```

Open the local URL printed by Streamlit (typically `http://localhost:8501`), upload or select a file in the sidebar, enter a prompt (or pick a preset), and click **Run Agent**.

## Running Evaluations

Run the deterministic offline evaluation suite (tests sandboxing, `read_file`/`write_file` PDF & text round-trips, `agent.py` wiring with a mocked model, and the Streamlit UI):

```powershell
python evals/run_evals.py
```

To also run the live end-to-end Groq LLM evaluations (requires a valid `GROQ_API_KEY` in `.env`):

```powershell
python evals/run_evals.py --live
```
