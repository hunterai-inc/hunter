"""Fill a throwaway Hunter home to look at the dashboard by hand: settings, one company that fits with three drafted
emails, five won deals with buyer quotes and amounts, two lost deals, three open deals (one past its close date), and
a sorted reply. Invented data only, on .example domains; never the owner's ~/.hunter.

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

from hunter import ingest, store  # noqa: E402
from hunter_outreach import registry  # noqa: E402

# The won deals again with their amounts and close dates, then lost and open ones, so Home's tiles read like a business.
DEALS = ("Record ID,Deal Name,Deal Stage,Associated Company,Company Domain,Amount,Close Date\n"
         "1,Fleet deal 1,Closed Won,Fleet 1,fleet1.example,8400,2026-09-12\n"
         "2,Fleet deal 2,Closed Won,Fleet 2,fleet2.example,12600,2026-09-30\n"
         "3,Fleet deal 3,Closed Won,Fleet 3,fleet3.example,6200,2026-10-14\n"
         "4,Fleet deal 4,Closed Won,Fleet 4,fleet4.example,15800,2026-10-28\n"
         "5,Fleet deal 5,Closed Won,Fleet 5,fleet5.example,9900,2026-11-18\n"
         "6,Fleet deal 6,Closed Lost,Fleet 6,fleet6.example,7300,2026-10-02\n"
         "7,Fleet deal 7,Closed Lost,Fleet 7,fleet7.example,11200,2026-11-05\n"
         "8,Fleet deal 8,Proposal,Fleet 8,fleet8.example,10400,2027-01-20\n"
         "9,Fleet deal 9,Negotiation,Fleet 9,fleet9.example,14500,2027-02-10\n"
         "10,Fleet deal 10,Proposal,Fleet 10,fleet10.example,5600,2026-12-01\n")


async def main() -> None:
    registry.register()
    with closing(store.connect()) as con:
        await conftest.drafted(con)
        folder = Path(tempfile.mkdtemp(prefix="hunter-seed-"))
        conftest.won_deals(con, folder)
        (folder / "deals.csv").write_text(DEALS)
        ingest.import_csv(con, folder / "deals.csv")
        conftest.reply_event(con, "p-seed", sort="interested")
    print(store.home())


asyncio.run(main())
