"""Web search (Lab 1 extra credit), served by LangSmith Managed Tools.

mda finds this file by its name, so agent.py doesn't need to import it. The
runtime signs in to LangSmith by itself. The search API key is stored in
LangSmith, not here.
"""

from managed_deepagents import define_mcp

mcp = define_mcp(
    servers={
        "search": {
            "transport": "http",
            # Must be in the same LangSmith region as the workspace (EU).
            "url": "https://eu.api.smith.langchain.com/v1/managed-tools/servers/tavily/mcp",
            "include_tools": ["tavily_web_search"],
        },
    },
)
