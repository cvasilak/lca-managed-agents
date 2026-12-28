"""Runtime schedules (Lab 2 stretch goal): let people schedule their own graphics.

The weekly stats card in schedules/ is declared in code and runs as the agent.
These schedules are created in a conversation and owned by the person who asked,
so they run as that person and can use their connections, like their Notion.

The owner is always the caller. It's never an argument, so the model can't pick
someone else's schedules.

These only work on a deployed agent: mda dev has no deployment to attach them to.
"""

from langchain.tools import tool
from managed_deepagents import ManagedDeepAgentRuntime, ScheduleNotFoundError

OWNER = {"type": "user"}
DEFAULT_TIMEZONE = "Europe/Athens"


def describe(item: dict) -> str:
    """One schedule on one line, like the agent should read it back."""
    when = f"cron {item['cron']}" if "cron" in item else f"once at {item.get('at')}"
    paused = " (paused)" if item["paused"] else ""
    return f"{item['id']}: {when}, {item['timezone']}{paused}: {item.get('prompt', '')}"


@tool(parse_docstring=True)
async def create_schedule(
    prompt: str, cron: str, runtime: ManagedDeepAgentRuntime, timezone: str = DEFAULT_TIMEZONE
) -> str:
    """Schedule a recurring design request for the person you're talking to.

    Only call this when the user asks for something on a repeating schedule.

    Args:
        prompt: The request to run each time. It starts a new conversation that can't
            see this one, so include everything it needs: the format, the design's
            name, and where the content comes from.
        cron: When to run it, as five cron fields: minute, hour, day of month, month,
            day of week. "0 9 * * 5" is every Friday at 9:00.
        timezone: The user's IANA time zone, like "Europe/Athens".
    """
    try:
        item = await runtime.schedules.create(owner=OWNER, cron=cron, timezone=timezone, prompt=prompt)
    except (ValueError, RuntimeError) as error:  # a bad cron or time zone, or nobody is signed in
        return f"Couldn't create the schedule: {error}"
    return f"Created {describe(item)}"


@tool
async def list_schedules(runtime: ManagedDeepAgentRuntime) -> str:
    """List the schedules that belong to the person you're talking to, with their IDs."""
    try:
        # Each person can have at most 20, so one page is enough.
        page = await runtime.schedules.list(owner=OWNER, limit=100)
    except (ValueError, RuntimeError) as error:
        return f"Couldn't list schedules: {error}"
    return "\n".join(describe(item) for item in page["items"]) or "No schedules yet."


@tool(parse_docstring=True)
async def cancel_schedule(schedule_id: str, runtime: ManagedDeepAgentRuntime) -> str:
    """Cancel one of the user's schedules for good.

    Args:
        schedule_id: The schedule's ID, from list_schedules.
    """
    try:
        await runtime.schedules.delete(schedule_id, owner=OWNER)
    except (ScheduleNotFoundError, ValueError):
        return f"There's no schedule {schedule_id} for this user. Check list_schedules."
    except RuntimeError as error:
        return f"Couldn't cancel {schedule_id}: {error}"
    return f"Cancelled {schedule_id}."
