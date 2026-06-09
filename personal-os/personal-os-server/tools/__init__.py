"""KIT MCP tool modules.

Each tool module exposes a dict of MCP tool name -> handler callable.
`personal_os_server` aggregates these dicts at startup and dispatches
JSON-RPC tools/call to the matching handler.
"""
