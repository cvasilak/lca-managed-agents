"""MCP servers the agent can use. mda finds this file by its name, so agent.py
doesn't need to import it.

- search (Lab 1 extra credit): web search, served by LangSmith Managed Tools.
  The runtime signs in to LangSmith by itself. The search API key is stored in
  LangSmith, not here.
- notion (Lab 2): the user's own documents. The connection is user-owned, so
  each person signs in once and the agent reads only their pages, as them.
"""

from managed_deepagents import connections, define_mcp

mcp = define_mcp(
    servers={
        "search": {
            "transport": "http",
            # Must be in the same LangSmith region as the workspace (EU).
            "url": "https://eu.api.smith.langchain.com/v1/managed-tools/servers/tavily/mcp",
            "auth": "langsmith",
            "include_tools": ["tavily_web_search"],
        },
        "notion": {
            "transport": "http",
            "url": "https://mcp.notion.com/mcp",
            "connection": connections.get("my-notion", {"type": "user"}),
            # Read-only: Notion's server can also edit and delete pages.
            "include_tools": ["notion-search", "notion-fetch"],
        },
    },
    # If a server can't be reached, leave its tools out instead of failing the agent.
    throw_on_load_error=False,
)
