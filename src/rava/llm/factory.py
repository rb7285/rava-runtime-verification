"""Build an LLM provider from config and environment variables.

Never hardcode API keys. Stage 1 does not instantiate a live client.
"""

from __future__ import annotations
