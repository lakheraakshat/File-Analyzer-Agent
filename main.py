from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st

from agent import run_agent

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"

PREVIEW_BYTE_LIMIT = 64 * 1024  # 64 KB
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
PRESET_PROMPTS = [
    ("Summarize", "Summarize the key points and overall purpose of this file."),
    ("Key Insights", "Extract the most important facts, rules, or takeaways from this file."),
    ("Action Items", "List any action items, requirements, or next steps mentioned in this file."),
]


def sanitize_filename(raw_name: str) -> str:
    """Return a safe single filename component or raise ValueError."""
    name = raw_name.replace("\\", "/").rsplit("/", 1)[-1].replace("\x00", "").strip()
    if not name or name in {".", ".."}:
        raise ValueError("Invalid filename.")
    return name


def format_bytes(size: int) -> str:
    """Format a byte count into a human-readable string."""
    if size == 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def list_stored_files() -> list[Path]:
    """Return all regular files in UPLOAD_DIR sorted by newest modified first."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    files = [p for p in UPLOAD_DIR.iterdir() if p.is_file() and p.name != ".gitkeep"]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files


def save_uploaded_files(uploaded_files: list) -> list[str]:
    """Save Streamlit UploadedFile objects into UPLOAD_DIR and return saved names."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved_names: list[str] = []
    upload_root = UPLOAD_DIR.resolve()

    for uploaded in uploaded_files:
        safe_name = sanitize_filename(uploaded.name)
        target = (upload_root / safe_name).resolve()
        if target.parent != upload_root:
            raise ValueError(f"Unsafe file path for '{uploaded.name}'.")
        target.write_bytes(uploaded.getbuffer())
        saved_names.append(safe_name)

    return saved_names


def render_file_preview(file_path: Path) -> None:
    """Display an image, UTF-8 text preview, or binary fallback for file_path."""
    suffix = file_path.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        st.image(str(file_path), caption=file_path.name, width="stretch")
        return

    file_size = file_path.stat().st_size
    with file_path.open("rb") as f:
        sample = f.read(PREVIEW_BYTE_LIMIT)

    if b"\x00" in sample:
        st.info(f"Binary file ({suffix or 'unknown type'}). Your agent in `agent.py` can read it from `{file_path}`.")
        return

    try:
        text = sample.decode("utf-8")
    except UnicodeDecodeError:
        st.info(f"Binary or non-UTF-8 file ({suffix or 'unknown type'}). Use Download to open it.")
        return

    if not text:
        st.info("This file is empty.")
        return

    st.code(text, language=None)
    if file_size > PREVIEW_BYTE_LIMIT:
        st.caption("Preview truncated to the first 64 KB.")


def init_session_state() -> None:
    """Initialize required Streamlit session state keys."""
    defaults: dict[str, object] = {
        "uploader_key": 0,
        "selected_file": "",
        "flash_message": "",
        "interactions": {},
        "prompt_input": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def render_sidebar(stored_files: list[Path]) -> None:
    """Render upload controls, file selector, and stored files list in the sidebar."""
    stored_names = [p.name for p in stored_files]

    with st.sidebar:
        st.header("File Manager")
        st.caption(f"Folder: `{UPLOAD_DIR.name}/`")

        uploaded = st.file_uploader(
            "Upload new file(s)",
            accept_multiple_files=True,
            key=f"uploader_{st.session_state.uploader_key}",
        )
        if uploaded:
            saved = save_uploaded_files(uploaded)
            if saved:
                st.session_state.selected_file = saved[-1]
                st.session_state.uploader_key += 1
                st.session_state.flash_message = (
                    f"Saved {', '.join(saved)} to `{UPLOAD_DIR.name}/` and selected `{saved[-1]}`."
                )
                st.rerun()

        st.divider()

        header_col, refresh_col = st.columns([3, 1.3])
        with header_col:
            st.subheader(f"Stored Files ({len(stored_files)})")
        with refresh_col:
            if st.button("Refresh", width="stretch"):
                st.rerun()

        if not stored_names:
            st.info("No files uploaded yet.")
            return

        current_index = (
            stored_names.index(st.session_state.selected_file)
            if st.session_state.selected_file in stored_names
            else 0
        )
        chosen = st.selectbox(
            "Select a file to work with",
            options=stored_names,
            index=current_index,
        )
        if chosen != st.session_state.selected_file:
            st.session_state.selected_file = chosen
            st.rerun()

        filter_text = st.text_input("Filter files", placeholder="Search by filename...")
        filtered_files = [
            p for p in stored_files if filter_text.strip().lower() in p.name.lower()
        ]

        if not filtered_files:
            st.caption("No files match your filter.")
        else:
            for file_path in filtered_files:
                stat = file_path.stat()
                modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
                is_selected = file_path.name == st.session_state.selected_file

                row_info, row_btn = st.columns([3.2, 1.4])
                with row_info:
                    prefix = "● " if is_selected else ""
                    st.markdown(f"**{prefix}{file_path.name}**")
                    st.caption(f"{format_bytes(stat.st_size)} • {modified}")
                with row_btn:
                    if st.button(
                        "Active" if is_selected else "Select",
                        key=f"sidebar_select_{file_path.name}",
                        type="primary" if is_selected else "secondary",
                        width="stretch",
                    ):
                        st.session_state.selected_file = file_path.name
                        st.rerun()


def render_selected_file_panel(selected_path: Path) -> None:
    """Render selected file metadata, preview, download/delete, and agent interaction."""
    stat = selected_path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")

    info_col, dl_col, del_col = st.columns([4, 1, 1])
    with info_col:
        st.subheader(f"Selected File: {selected_path.name}")
        st.caption(f"{format_bytes(stat.st_size)} • Modified {modified} • `{selected_path}`")
    with dl_col:
        st.download_button(
            "Download",
            data=selected_path.read_bytes(),
            file_name=selected_path.name,
            width="stretch",
        )
    with del_col:
        if st.button("Delete", type="secondary", width="stretch"):
            deleted_name = selected_path.name
            selected_path.unlink(missing_ok=True)
            st.session_state.interactions.pop(deleted_name, None)
            st.session_state.selected_file = ""
            st.session_state.flash_message = f"Deleted `{deleted_name}` from `{UPLOAD_DIR.name}/`."
            st.rerun()

    with st.expander("Preview Selected File", expanded=False):
        render_file_preview(selected_path)

    st.divider()
    st.subheader("Interact with File")

    # Apply queued prompt updates before instantiating the text_area widget.
    if st.session_state.pop("clear_prompt", False):
        st.session_state.prompt_input = ""
    if "pending_preset" in st.session_state:
        st.session_state.prompt_input = st.session_state.pop("pending_preset")

    preset_cols = st.columns(len(PRESET_PROMPTS))
    for idx, (label, preset_text) in enumerate(PRESET_PROMPTS):
        with preset_cols[idx]:
            if st.button(label, key=f"preset_{idx}", width="stretch"):
                st.session_state.pending_preset = preset_text
                st.rerun()

    prompt = st.text_area(
        "Write your prompt",
        key="prompt_input",
        placeholder=f"Ask something about {selected_path.name}...",
        height=120,
    )

    file_history: list[dict[str, str]] = st.session_state.interactions.get(selected_path.name, [])

    action_col, clear_col, _ = st.columns([1.4, 1.2, 3.4])
    with action_col:
        run_clicked = st.button("Run Agent", type="primary", width="stretch")
    with clear_col:
        if st.button("Clear History", disabled=not file_history, width="stretch"):
            st.session_state.interactions[selected_path.name] = []
            st.rerun()

    if run_clicked:
        cleaned_prompt = prompt.strip()
        if not cleaned_prompt:
            st.warning("Please enter a prompt before running the agent.")
        else:
            with st.spinner(f"Running agent on {selected_path.name}..."):
                try:
                    response = run_agent(selected_path, cleaned_prompt, file_history)
                except Exception as exc:
                    st.error(f"Agent execution failed: {exc}")
                else:
                    file_history.append({"prompt": cleaned_prompt, "response": response})
                    st.session_state.interactions[selected_path.name] = file_history
                    st.session_state.clear_prompt = True
                    st.rerun()

    st.divider()
    st.subheader("Agent Output & History")

    if not file_history:
        st.info("No interactions yet for this file. Write a prompt above and click **Run Agent**.")
        return

    for turn in reversed(file_history):
        with st.chat_message("user"):
            st.markdown(turn["prompt"])
        with st.chat_message("assistant"):
            st.markdown(turn["response"])


def main() -> None:
    st.set_page_config(page_title="File Analyzer Agent", layout="wide")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    init_session_state()

    stored_files = list_stored_files()
    stored_names = [p.name for p in stored_files]
    if st.session_state.selected_file not in stored_names:
        st.session_state.selected_file = stored_names[0] if stored_names else ""

    render_sidebar(stored_files)

    st.title("File Analyzer Agent")
    if st.session_state.flash_message:
        st.success(st.session_state.flash_message)
        st.session_state.flash_message = ""

    if not st.session_state.selected_file:
        st.info("Upload a file in the sidebar to start interacting with it.")
        return

    selected_path = UPLOAD_DIR / st.session_state.selected_file
    if not selected_path.is_file():
        st.warning("The selected file no longer exists in the folder.")
        return

    render_selected_file_panel(selected_path)


if __name__ == "__main__":
    main()
