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
