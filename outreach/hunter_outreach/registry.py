"""Outreach's actions join the brain's preview-then-run list. Some have a step that runs after the yes."""

from __future__ import annotations

from hunter import actions

from . import batch, export, find, login, plan, sender, settings, target

MODULES = [settings, target, find, batch, sender, login, plan, export]
HOOKS: dict = {}


def register() -> None:
    for module in MODULES:
        actions.ACTIONS.update(module.ACTIONS)
        HOOKS.update(getattr(module, "HOOKS", {}))


async def run(con, preview_id: str, actor: str) -> dict:
    """Run a previewed action once, as `actor`, then its after-the-yes step. Chat (outreach_run) and the dashboard
    both come here. A failing step is reported, not hidden: the action itself has committed."""
    done = actions.run(con, preview_id, actor)
    hook = HOOKS.get(done["done"])
    if not hook:
        return done
    try:
        return {**done, "then": await hook(con, {**done, "actor": actor})}
    except Exception as error:
        return {**done, "then": {"error": f"{type(error).__name__}: {error}",
                                 "note": "The action itself finished; do not run it again. Ask Hunter for the "
                                         "status to see where things stand."}}
