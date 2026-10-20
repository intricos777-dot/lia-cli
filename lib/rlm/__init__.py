# Watermark: Living_Sin (intricos777-dot) + AI agents (Hermes, Lia, opencode) - collaborative work
"""Local-only Lia harness state model, derived from Prime Agent RLM runtime.

This is a vendored, hardened subset. It contains no network, auth, token,
host-request, or Jupyter dependencies. All state is local JSON only.
"""
from .harness import HarnessEntry, HarnessScope, HarnessState, RefinementEvent, get_harness_state

__all__ = ["HarnessEntry", "HarnessScope", "HarnessState", "RefinementEvent", "get_harness_state"]
