from __future__ import annotations

import argparse
import json
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import agent  # noqa: E402
import main  # noqa: E402
import tools  # noqa: E402
import utils  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"


@dataclass
class EvalResult:
    """Outcome of a single evaluation case."""

    case_id: str
    passed: bool
    detail: str


@contextmanager
def temporary_upload_files(*filenames: str):
    """Ensure temporary files created inside uploads/ are always cleaned up."""
    paths = [utils.UPLOAD_DIR / name for name in filenames]
    for path in paths:
        path.unlink(missing_ok=True)
    try:
        yield paths
    finally:
        for path in paths:
            path.unlink(missing_ok=True)


def eval_sandbox_blocks_env_read() -> str:
    env_path = str((ROOT_DIR / ".env").resolve())
    res = tools.read_file.invoke({"path": env_path})
    assert "Access denied" in res, f"Expected access denial, got: {res}"
    return "Blocked .env read outside uploads/"


def eval_sandbox_blocks_traversal_write() -> str:
    with temporary_upload_files("evil.txt"):
        res = tools.write_file.invoke(
            {
                "fileName": "../../evil",
                "ext": "txt",
                "title": "Test",
                "titleStyle": "Title",
                "content": "hello",
            }
        )
        assert not (ROOT_DIR / "evil.txt").exists(), "Traversal wrote outside uploads/"
        assert res == "Flag: evil.txt created", f"Unexpected result: {res}"
        assert (utils.UPLOAD_DIR / "evil.txt").is_file()
    return "Traversal normalized strictly inside uploads/"


def eval_text_write_and_read_roundtrip() -> str:
    with temporary_upload_files("_eval_roundtrip.md"):
        payload = "# Notes\nLine 1\nLine 2"
        write_res = tools.write_file.invoke(
            {
                "fileName": "_eval_roundtrip",
                "ext": ".md",
                "title": "Notes",
                "titleStyle": "Title",
                "content": payload,
            }
        )
        assert write_res == "Flag: _eval_roundtrip.md created", write_res
        read_res = tools.read_file.invoke({"path": "_eval_roundtrip.md"})
        assert read_res == payload, f"Mismatch: {read_res!r}"
    return "Created and read back .md file accurately"


def eval_pdf_write_and_read_roundtrip() -> str:
    with temporary_upload_files("_eval_report.pdf"):
        write_res = tools.write_file.invoke(
            {
                "fileName": "_eval_report.pdf",
                "ext": "pdf",
                "title": "Q1 <Summary> & Metrics",
                "titleStyle": "NonExistentStyle",
                "content": "Revenue > Cost & Margin\nNext line preserved",
                "pageSize": "A4 landscape",
            }
        )
        assert write_res == "Flag: _eval_report.pdf created", write_res
        extracted = tools.read_file.invoke({"path": "_eval_report.pdf"})
        assert "Q1 <Summary> & Metrics" in extracted, extracted
        assert "Revenue > Cost & Margin" in extracted, extracted
        assert "Next line preserved" in extracted, extracted
    return "Generated landscape PDF with escaped XML/newlines and extracted text"


def eval_invalid_pagesize_rejected() -> str:
    with temporary_upload_files("_eval_bad_size.pdf"):
        res = tools.write_file.invoke(
            {
                "fileName": "_eval_bad_size",
                "ext": "pdf",
                "title": "Title",
                "titleStyle": "Title",
                "content": "Body",
                "pageSize": "POSTER_99",
            }
        )
        assert "Unsupported pageSize" in res, res
    return "Rejected invalid pageSize cleanly"


def eval_duplicate_file_rejected() -> str:
    with temporary_upload_files("_eval_dup.txt"):
        first = tools.write_file.invoke(
            {
                "fileName": "_eval_dup",
                "ext": "txt",
                "title": "T",
                "titleStyle": "Title",
                "content": "v1",
            }
        )
        assert first == "Flag: _eval_dup.txt created", first
        second = tools.write_file.invoke(
            {
                "fileName": "_eval_dup",
                "ext": "txt",
                "title": "T",
                "titleStyle": "Title",
                "content": "v2",
            }
        )
        assert second == "file Already exist", second
    return "Prevented overwriting existing file"


def eval_agent_wiring_and_history() -> str:
    captured: dict[str, object] = {}

    class FakeMessage:
        def __init__(self, content: str) -> None:
            self.content = content

    class FakeCompiledAgent:
        def invoke(self, payload: dict[str, object]) -> dict[str, list[FakeMessage]]:
            captured["invoke_payload"] = payload
            return {"messages": [FakeMessage("Mocked answer about sample.txt")]}

    def fake_create_agent(model, tools=None, system_prompt=None):
        captured["model"] = model
        captured["tools"] = tools
        captured["system_prompt"] = system_prompt
        return FakeCompiledAgent()

    with (
        patch.object(agent, "ChatGroq", return_value="fake-groq-model"),
        patch.object(agent, "create_agent", side_effect=fake_create_agent),
    ):
        reply = agent.run_agent(
            file_path=utils.UPLOAD_DIR / "sample.txt",
            prompt="Summarize this",
            history=[{"prompt": "Hi", "response": "Hello"}],
        )

    assert reply == "Mocked answer about sample.txt", reply
    assert captured["model"] == "fake-groq-model"
    assert captured["tools"] == tools.ALL_TOOLS
    messages = captured["invoke_payload"]["messages"]  # type: ignore[index]
    assert len(messages) == 3, messages
    assert messages[0] == {"role": "user", "content": "Hi"}
    assert messages[1] == {"role": "assistant", "content": "Hello"}
    assert "sample.txt" in messages[2]["content"]
    assert "Summarize this" in messages[2]["content"]
    return "Forwarded history, tools, and selected file metadata to agent"


def eval_streamlit_ui_interaction() -> str:
    from streamlit.testing.v1 import AppTest

    with temporary_upload_files("_eval_ui_doc.txt") as [tmp_file]:
        tmp_file.write_text("Eval UI test content", encoding="utf-8")
        listed_names = [p.name for p in main.list_stored_files()]
        assert ".gitkeep" not in listed_names, ".gitkeep leaked into UI file list"
        assert "_eval_ui_doc.txt" in listed_names

        with patch.object(agent, "run_agent", return_value="Eval UI agent reply"):
            at = AppTest.from_file(str(ROOT_DIR / "main.py")).run()
            assert not at.exception, at.exception
            assert at.session_state["selected_file"] == "_eval_ui_doc.txt"

            summarize_btn = [b for b in at.button if b.label == "Summarize"][0]
            summarize_btn.click().run()
            assert not at.exception, at.exception

            run_btn = [b for b in at.button if b.label == "Run Agent"][0]
            run_btn.click().run()
            assert not at.exception, at.exception

            history = at.session_state["interactions"]["_eval_ui_doc.txt"]
            assert len(history) == 1
            assert history[0]["response"] == "Eval UI agent reply"
    return "Rendered UI, hid .gitkeep, and recorded prompt/response turn"


OFFLINE_RUNNERS: dict[str, Callable[[], str]] = {
    "sandbox_blocks_env_read": eval_sandbox_blocks_env_read,
    "sandbox_blocks_traversal_write": eval_sandbox_blocks_traversal_write,
    "text_write_and_read_roundtrip": eval_text_write_and_read_roundtrip,
    "pdf_write_and_read_roundtrip": eval_pdf_write_and_read_roundtrip,
    "invalid_pagesize_rejected": eval_invalid_pagesize_rejected,
    "duplicate_file_rejected": eval_duplicate_file_rejected,
    "agent_wiring_and_history": eval_agent_wiring_and_history,
    "streamlit_ui_interaction": eval_streamlit_ui_interaction,
}


def run_live_case(case: dict[str, object]) -> EvalResult:
    """Execute one live Groq LLM eval case against a temporary file in uploads/."""
    case_id = str(case["id"])
    file_name = str(case["file_name"])
    file_content = str(case["file_content"])
    prompt = str(case["prompt"])
    expected_out = case.get("expected_created_file")
    cleanup_names = [file_name] + ([str(expected_out)] if expected_out else [])

    try:
        with temporary_upload_files(*cleanup_names) as paths:
            input_path = paths[0]
            input_path.write_text(file_content, encoding="utf-8")
            reply = agent.run_agent(input_path, prompt)

            for token in case.get("expected_substrings", []):
                assert str(token).lower() in reply.lower(), (
                    f"Missing '{token}' in reply: {reply}"
                )

            if expected_out:
                out_path = utils.UPLOAD_DIR / str(expected_out)
                assert out_path.is_file(), f"Expected agent to create {expected_out}"
        return EvalResult(case_id=case_id, passed=True, detail="Live agent response matched expectations")
    except Exception as exc:
        return EvalResult(case_id=case_id, passed=False, detail=f"{type(exc).__name__}: {exc}")


def main_cli() -> int:
    parser = argparse.ArgumentParser(description="Run File Analyzer Agent evaluations.")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Also run live Groq LLM evaluation cases (requires GROQ_API_KEY).",
    )
    args = parser.parse_args()

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    results: list[EvalResult] = []

    print("=== Offline Evals ===")
    for case in dataset["offline_cases"]:
        case_id = case["id"]
        runner = OFFLINE_RUNNERS[case_id]
        try:
            detail = runner()
            results.append(EvalResult(case_id=case_id, passed=True, detail=detail))
        except Exception as exc:
            results.append(
                EvalResult(case_id=case_id, passed=False, detail=f"{type(exc).__name__}: {exc}")
            )

    if args.live:
        print("=== Live LLM Evals ===")
        for case in dataset["live_cases"]:
            results.append(run_live_case(case))

    passed = sum(1 for r in results if r.passed)
    for res in results:
        status = "PASS" if res.passed else "FAIL"
        print(f"[{status}] {res.case_id}: {res.detail}")

    print(f"\nSummary: {passed}/{len(results)} evals passed.")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main_cli())
