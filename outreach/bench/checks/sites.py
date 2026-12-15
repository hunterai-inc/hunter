"""Forty invented dental practice websites with known answers to three checks.

Each of the eight combinations of answers appears five times, in five different wordings, so
a reader that only matches one phrase does badly. Every name and domain is invented.
"""

from __future__ import annotations

from itertools import product

WORDS = {
    "phone_only_booking": (
        ["Appointments are made by phone only.", "Call us to book; we do not take bookings online.",
         "To book, ring the front desk during opening hours.", "Bookings by telephone only, please.",
         "We have no online booking. Please phone us."],
        ["Book online in under a minute.", "Use our online booking page to choose a time.",
         "Pick a slot in our online scheduler.", "Book your visit online, any time of day.",
         "Online booking is open around the clock."],
    ),
    "several_dentists": (
        ["Dr. Patel and Dr. Okafor lead our team of dentists.", "Our three dentists share the care of every family.",
         "Meet our dentists: Dr. Lin, Dr. Ruiz and Dr. Ahmed.", "Two dentists work here full time.",
         "Our dental team includes four dentists."],
        ["Dr. Morgan is the only dentist at the practice.", "You will always see Dr. Kim, our dentist.",
         "Our practice is run by one dentist, Dr. Silva.", "Dr. Novak treats every patient herself.",
         "A single dentist, Dr. Brennan, sees all patients."],
    ),
    "evening_hours": (
        ["Open until 8 pm on Tuesdays and Thursdays.", "Saturday mornings by appointment.",
         "Late opening every Wednesday until 7.30 pm.", "We are open on Saturdays from 9 to 1.",
         "Evening appointments are available twice a week."],
        ["Open Monday to Friday, 9 am to 5 pm.", "We close at 5 pm and are closed at weekends.",
         "Hours: weekdays 8.30 to 4.30.", "Closed on Saturdays and Sundays.",
         "Our last appointment of the day is at 4 pm."],
    ),
}
SLUGS = list(WORDS)


def build() -> list[dict]:
    out = []
    for combo_number, combo in enumerate(product(("yes", "no"), repeat=3)):
        for wording in range(5):
            n = combo_number * 5 + wording
            truth = dict(zip(SLUGS, combo))
            line = lambda slug: WORDS[slug][0 if truth[slug] == "yes" else 1][wording]
            domain = f"bench{n}.example"
            evidence = {
                "evening_hours": {"url": f"https://{domain}/", "line": line("evening_hours")},
                "phone_only_booking": {"url": f"https://{domain}/booking", "line": line("phone_only_booking")},
                "several_dentists": {"url": f"https://{domain}/team", "line": line("several_dentists")},
            }
            out.append({"name": f"Bench practice {n}", "truth": truth, "evidence": evidence, "pages": [
                {"url": f"https://{domain}/", "text": f"Bench practice {n}\nFamily dentistry.\n{line('evening_hours')}"},
                {"url": f"https://{domain}/booking", "text": f"Booking\n{line('phone_only_booking')}"},
                {"url": f"https://{domain}/team", "text": f"Our team\n{line('several_dentists')}"},
            ]})
    return out
