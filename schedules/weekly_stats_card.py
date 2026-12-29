"""The weekly stats card (Lab 2).

Declared schedules run as the agent, not as a person, so this uses data the
agent owns (get_weekly_metrics), not anyone's Notion.

Every run shares one persistent thread, so the agent can see the cards it made
in earlier weeks. `mda deploy` creates that thread from the agent's name and this
file's name, so renaming this file starts a new, empty thread.

The PNG is posted by share_scheduled_card, and auto_post then posts the reply's
text to the same channel (Lab 3 stretch goal). Schedules are read at deploy time
and can't read .env, so keep this ID the same as REQUEST_SLACK_CHANNEL_ID.
"""

from managed_deepagents import define_schedule

schedule = define_schedule(
    cron="0 9 * * 1",  # 9am every Monday
    timezone="Europe/Athens",
    prompt=(
        "Make this week's stats card. Call get_weekly_metrics, pick the two most "
        "interesting numbers, and make a social-card named weekly-stats. Show the "
        "change from last week. Your earlier weekly cards, if any, are in this "
        "conversation. Compare with the most recent one: in your reply, say which "
        "numbers it featured and how they have moved since. If there isn't one, "
        "say this is the first. Once the PNG is final, call share_scheduled_card "
        "once to post it to Slack. If that fails, say why in your reply."
    ),
    thread={"mode": "persistent"},
    auto_post={"provider": "slack", "conversation_id": "C0D1GGCGWF2"},
)
