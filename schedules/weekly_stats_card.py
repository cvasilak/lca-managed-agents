"""The weekly stats card (Lab 2).

Declared schedules run as the agent, not as a person, so this uses data the
agent owns (get_weekly_metrics), not anyone's Notion.
"""

from managed_deepagents import define_schedule

schedule = define_schedule(
    cron="0 9 * * 1",  # 9am every Monday
    timezone="Europe/Athens",
    prompt=(
        "Make this week's stats card. Call get_weekly_metrics, pick the two most "
        "interesting numbers, and make a social-card named weekly-stats. Show the "
        "change from last week."
    ),
)
