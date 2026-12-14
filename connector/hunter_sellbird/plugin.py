"""What Sellbird loads at start-up: Hunter's heartbeat step and its send rule."""

from __future__ import annotations

import logging
from importlib.metadata import version

from . import gate, tick

SUPPORTED = ("0.5.0",)
logger = logging.getLogger("hunter_sellbird")


def install(registry) -> None:
    found = version("sellbird")
    if found not in SUPPORTED:
        # Refusing to load would stop all of Sellbird, replies included. Hold cold email instead.
        logger.error(f"Hunter supports Sellbird {', '.join(SUPPORTED)}, not {found}. Cold email waits until they match.")
        registry.add_send_rule(gate.NAME, _unsupported(found))
        return
    registry.add_tick_step("hunter.check", tick.step)
    registry.add_send_rule(gate.NAME, gate.rule)


def _unsupported(found: str):
    async def hold(check):
        from sellbird.send_hooks import Hold

        return Hold(f"Hunter does not support Sellbird {found} yet") if check.cold else None

    return hold
