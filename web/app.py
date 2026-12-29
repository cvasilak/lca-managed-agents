"""A web page for the design studio (Lab 3 stretch goal).

Run it from the project root:

    uv run --env-file .env streamlit run web/app.py

This code runs on your machine, not in the browser, so the LangSmith API key is
never sent to the page. There's no sign-in: whoever can open the page acts as the
key's owner, so .streamlit/config.toml keeps it on localhost.
"""

import base64
import os
from pathlib import PurePosixPath

import streamlit as st
from langgraph_sdk import get_sync_client

ASSISTANT_ID = "design-studio"  # the agent's name in agent.py
STEPS = {
    "write_file": "Drawing the design",
    "edit_file": "Making changes",
    "execute": "Rendering",
    "read_file": "Checking the result",
    "task": "Asking the critic for a review",
    "tavily_web_search": "Searching the web",
    "notion-search": "Searching your Notion",
    "notion-fetch": "Reading your Notion",
    "publish_design": "Publishing",
}


@st.cache_resource
def get_client():
    return get_sync_client(
        url=os.environ["DEPLOYMENT_API_URL"], api_key=os.environ["LANGSMITH_API_KEY"]
    )


def blocks_of(message: dict) -> list[dict]:
    content = message.get("content") or []
    return [{"type": "text", "text": content}] if isinstance(content, str) else content


def text_of(message: dict) -> str:
    return "".join(b.get("text", "") for b in blocks_of(message) if b.get("type") == "text")


def image_of(message: dict) -> bytes | None:
    """The PNG in a read_file result, if it has one."""
    for block in blocks_of(message):
        data = block.get("base64") or (block.get("source") or {}).get("data")
        if block.get("type") == "image" and data:
            return base64.b64decode(data)
    return None


def step_of(call: dict) -> str | None:
    """A tool call in plain words, or None if it isn't worth showing."""
    if call["name"] == "read_file" and "/workspace/out/" not in str(call["args"].get("file_path")):
        return None  # reading its own skills and notes
    return STEPS.get(call["name"])


def turns_of(messages: list[dict]) -> list[dict]:
    """Group messages into turns: what the person asked, the reply, and the designs.

    The agent opens each PNG with read_file to check it, so the finished design is
    already in the conversation. Only the last version of each file is kept.
    """
    turns: list[dict] = []
    paths: dict[str, str] = {}  # read_file call ID -> file path
    for message in messages:
        if message["type"] == "human":
            turns.append({"ask": text_of(message), "reply": "", "designs": {}})
        elif not turns:
            continue
        elif message["type"] == "ai":
            for call in message.get("tool_calls") or []:
                if call["name"] == "read_file":
                    paths[call["id"]] = str(call["args"].get("file_path", ""))
            turns[-1]["reply"] = text_of(message) or turns[-1]["reply"]
        elif message["type"] == "tool":
            path = paths.get(message.get("tool_call_id", ""), "")
            image = image_of(message)
            if image and path.startswith("/workspace/out/"):
                turns[-1]["designs"][PurePosixPath(path).name] = image
    return turns


def show_turn(turn: dict, index: int) -> None:
    st.chat_message("user").markdown(turn["ask"])
    if not turn["reply"] and not turn["designs"]:
        return
    with st.chat_message("assistant"):
        st.markdown(turn["reply"])
        for name, image in turn["designs"].items():
            st.image(image, caption=name, width=480)
            st.download_button(
                f"Download {name}", image, file_name=name, mime="image/png", key=f"{index}-{name}"
            )


def run_agent(**run) -> None:
    """Start or resume a run, and show its progress until it ends or pauses."""
    if "thread" not in st.query_params:
        st.query_params["thread"] = client.threads.create()["thread_id"]

    with st.chat_message("assistant"):
        status = st.status("Working on it. A design usually takes a few minutes.")
        reply = st.empty()
        for event in client.runs.stream(
            st.query_params["thread"],
            ASSISTANT_ID,
            stream_mode=["messages", "updates"],
            on_disconnect="continue",  # closing the page doesn't stop the design
            multitask_strategy="reject",
            **run,
        ):
            if event.event == "error":
                raise RuntimeError(event.data.get("message", "The run failed."))
            if event.event == "messages/partial":
                for message in event.data:
                    if message.get("type") == "ai":
                        # Each event has the whole message so far, so replace the text.
                        reply.markdown(text_of(message))
            elif event.event == "updates":
                for update in event.data.values():
                    messages = update.get("messages") if isinstance(update, dict) else None
                    for message in messages if isinstance(messages, list) else []:
                        for call in message.get("tool_calls") or []:
                            if step := step_of(call):
                                status.write(step)


def show_pause(interrupt: dict) -> dict | None:
    """Show what a paused run is waiting for. Returns the answer once there is one."""
    value = interrupt["value"]
    if value.get("type") == "credential_authorization_required":
        st.info(value.get("message", "Connect your accounts to continue."))
        for credential in value["credentials"]:
            if credential.get("connect_url"):
                st.link_button(f"Connect {credential['slug']}", credential["connect_url"])
        return {} if st.button("I've connected, continue") else None

    actions = value.get("action_requests")
    if not actions:
        st.warning("This run is waiting for something this page can't show. Open it in Studio.")
        return None

    st.warning("The agent needs your approval. Approving a publish posts to the public Slack channel.")
    for action in actions:
        st.markdown(f"**{action['name']}**")
        st.json(action.get("args") or action.get("arguments") or {})
    approve, reject, _ = st.columns([1, 1, 4])
    if approve.button("Approve", type="primary"):
        return {"decisions": [{"type": "approve"} for _ in actions]}
    if reject.button("Reject"):
        return {"decisions": [{"type": "reject"} for _ in actions]}
    return None


st.set_page_config(page_title="Northbeam Design Studio", page_icon="☕")
st.title("Northbeam Design Studio")

missing = [k for k in ("DEPLOYMENT_API_URL", "LANGSMITH_API_KEY") if not os.environ.get(k)]
if missing:
    st.error(f"Set {' and '.join(missing)} in .env, and start the app with --env-file .env.")
    st.stop()

client = get_client()

if st.sidebar.button("New conversation"):
    st.query_params.clear()
    st.rerun()

thread_id = st.query_params.get("thread")
state = client.threads.get_state(thread_id) if thread_id else {}
messages = (state.get("values") or {}).get("messages") or []
busy = bool(thread_id) and client.threads.get(thread_id)["status"] == "busy"

if not messages:
    st.caption("Ask for a card, a chart, or a slide.")
for index, turn in enumerate(turns_of(messages)):
    show_turn(turn, index)

if busy:
    st.info("Still working on the last request.")
    if st.button("Refresh"):
        st.rerun()
    st.stop()

run = None
interrupts = state.get("interrupts") or []
if interrupts:
    answer = show_pause(interrupts[0])
    if answer is not None:
        run = {"command": {"resume": {interrupts[0]["id"]: answer}}}

prompt = st.chat_input("What should I make?", disabled=bool(interrupts))
if prompt:
    st.chat_message("user").markdown(prompt)
    run = {"input": {"messages": [{"role": "user", "content": prompt}]}}

if run:
    try:
        run_agent(**run)
    except Exception as error:  # show it on the page instead of a stack trace
        st.error(f"Something went wrong: {error}")
        st.stop()
    st.rerun()
