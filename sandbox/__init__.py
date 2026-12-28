"""The agent's own computer (Lab 2).

Each thread gets its own sandbox, which gives the agent the execute tool. The
render skill uses it to turn an SVG into a PNG the agent can look at. setup.sh
installs what the renderer needs.
"""

from managed_deepagents import define_sandbox

sandbox = define_sandbox(
    docker_image="python:3.12-slim-bookworm",
    default_timeout=300,
    idle_ttl_seconds=1800,
)
