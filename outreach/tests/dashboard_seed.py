"""Fill a throwaway Hunter home to look at the dashboard by hand: settings, one company that fits with three drafted
emails, five won deals with buyer quotes, and a sorted reply. Invented data only; never the owner's ~/.hunter.

    uv run --project outreach python outreach/tests/dashboard_seed.py

It prints the HUNTER_HOME it filled. Then start the dashboard there and open the link it prints:

    HUNTER_HOME=<that folder> uv run --project outreach hunter-outreach dashboard
    HUNTER_HOME=<that folder> uv run --project outreach hunter-outreach dashboard --stop
"""

import asyncio
import sys
import tempfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import conftest  # noqa: E402  (sets HUNTER_HOME to a new temporary folder before Sellbird is imported)

from hunter import store  # noqa: E402
from hunter_outreach import registry  # noqa: E402


async def main() -> None:
    registry.register()
    with closing(store.connect()) as con:
        await conftest.drafted(con)
        conftest.won_deals(con, Path(tempfile.mkdtemp(prefix="hunter-seed-")))
        conftest.reply_event(con, "p-seed", sort="interested")
    print(store.home())


asyncio.run(main())
