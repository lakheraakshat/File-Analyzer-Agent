from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_groq import ChatGroq

from tools import ALL_TOOLS

load_dotenv()


def run_agent(
    file_path: Path,
    prompt: str,
    history: list[dict[str, str]] | None = None,
) -> str:
    """Run the file-reading agent for the selected file and user prompt."""
    file_agent = create_agent(
        model=ChatGroq(model="openai/gpt-oss-120b"),
        tools=ALL_TOOLS,
        system_prompt=(
            "You are a helpful assistant whose only job is to read and write the selected file "
            "using the read_file and write_file tool and answer questions strictly related to that file."
        ),
    )

    messages: list[dict[str, str]] = []
    for turn in history or []:
        messages.append({"role": "user", "content": turn["prompt"]})
        messages.append({"role": "assistant", "content": turn["response"]})

    messages.append(
        {
            "role": "user",
            "content": (
                f"Selected file name: {file_path.name}\n"
                f"Selected file path: {file_path}\n\n"
                f"User request: {prompt}"
            ),
        }
    )

    agent_response = file_agent.invoke({"messages": messages})
    content = agent_response["messages"][-1].content
    return content if isinstance(content, str) else str(content)
