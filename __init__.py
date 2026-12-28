"""plugin-audit - Read only Hermes Space: catalog audit dashboard.

No backend tools — everything is a GET endpoint served by the
dashboard API at /api/plugins/plugin-audit/.
Desktop page lives in desktop-plugins/plugin-audit/plugin.js.
"""

from __future__ import annotations


def register(ctx) -> None:
    """Register nothing; this plugin is read-only.

    The dashboard API is mounted automatically by the Hermes plugin loader.
    No ctx.register_tool calls are needed.
    """
    # Read-only plugin: no tools, no hooks.
    # Dashboard endpoints (/summary, /search, /health) are served via FastAPI.
    pass
