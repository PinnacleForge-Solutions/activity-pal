"""Load (or remove) sample data for local development and demos.

Usage:
    python seed.py          # add sample data (skipped if it's already there)
    python seed.py --clear  # remove the sample data again

The data is generated from a fixed random seed, so every run produces the
same users, scores and rankings. Entry dates are relative to today, so the
"current" leaderboards always have recent activity.
"""

import argparse
import logging
import random
from datetime import datetime, timedelta, timezone

from db import get_connection

logger = logging.getLogger(__name__)

USERS = [
    ("maya_r", "Maya Rodriguez"),
    ("jordan_k", "Jordan Kim"),
    ("priya_s", "Priya Shah"),
    ("sam_okafor", "Sam Okafor"),
    ("lena_w", "Lena Weber"),
    ("dev_patel", "Dev Patel"),
    ("chris_m", "Chris Moreau"),
    ("ava_t", "Ava Thompson"),
    ("noah_b", "Noah Brooks"),
    ("zoe_l", "Zoe Lin"),
]

COMMUNITIES = [
    # slug, name, location, member usernames (first one is admin)
    ("maple-grove", "Maple Grove Neighbours", "Maple Grove",
     ["maya_r", "jordan_k", "priya_s", "sam_okafor", "lena_w", "ava_t"]),
    ("riverside-run-club", "Riverside Run Club", "Riverside Park",
     ["dev_patel", "chris_m", "maya_r", "noah_b", "zoe_l", "sam_okafor"]),
]

ACTIVITIES = [
    ("Walking", "steps"),
    ("Running", "km"),
    ("Cycling", "km"),
    ("Push-ups", "reps"),
    ("Plank", "seconds"),
]

# How each activity's entry values are generated: (low, high, decimal places).
VALUE_RANGES = {
    "Walking": (3000, 14000, 0),
    "Running": (2.5, 15.0, 1),
    "Cycling": (8.0, 60.0, 1),
    "Push-ups": (10, 60, 0),
    "Plank": (30, 240, 0),
}


def _month_start(dt: datetime) -> datetime:
    return dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _leaderboards(now: datetime):
    """(community slug, activity, name, scoring, starts_at, ends_at)."""
    this_month = _month_start(now)
    next_month = _month_start(this_month + timedelta(days=32))
    last_month = _month_start(this_month - timedelta(days=1))
    month = this_month.strftime("%B")
    return [
        ("maple-grove", "Walking", f"{month} Step Challenge", "sum", this_month, next_month),
        ("maple-grove", "Push-ups", "Push-up Personal Best", "max", now - timedelta(days=60), None),
        ("maple-grove", "Plank", "Plank Showdown", "max", now - timedelta(days=30), None),
        ("riverside-run-club", "Running", f"{month} Distance", "sum", this_month, next_month),
        ("riverside-run-club", "Running",
         f"{last_month.strftime('%B')} Distance", "sum", last_month, this_month),
        ("riverside-run-club", "Cycling", "Longest Ride", "max", now - timedelta(days=45), None),
    ]


def seed() -> None:
    rng = random.Random(42)
    now = datetime.now(timezone.utc)

    with get_connection(direct=True) as conn, conn.transaction():
        x = conn.execute
        if x("SELECT 1 FROM communities WHERE slug = %s", (COMMUNITIES[0][0],)).fetchone():
            logger.info("Sample data is already loaded; nothing to do. "
                        "Run 'python seed.py --clear' first to reload it.")
            return

        user_ids = {
            username: x(
                "INSERT INTO users (username, display_name) VALUES (%s, %s) RETURNING id",
                (username, name),
            ).fetchone()[0]
            for username, name in USERS
        }

        community_ids, members = {}, {}
        for slug, name, location, usernames in COMMUNITIES:
            cid = x(
                "INSERT INTO communities (name, slug, location) VALUES (%s, %s, %s) RETURNING id",
                (name, slug, location),
            ).fetchone()[0]
            community_ids[slug], members[slug] = cid, usernames
            for i, username in enumerate(usernames):
                x(
                    "INSERT INTO community_members (community_id, user_id, role) VALUES (%s, %s, %s)",
                    (cid, user_ids[username], "admin" if i == 0 else "member"),
                )

        activity_ids = {
            name: x(
                "INSERT INTO activities (name, unit) VALUES (%s, %s) "
                "ON CONFLICT (name) DO UPDATE SET unit = activities.unit RETURNING id",
                (name, unit),
            ).fetchone()[0]
            for name, unit in ACTIVITIES
        }

        entry_count = 0
        boards = _leaderboards(now)
        for slug, activity, name, scoring, starts_at, ends_at in boards:
            lb_id = x(
                "INSERT INTO leaderboards (community_id, activity_id, name, scoring, starts_at, ends_at) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (community_ids[slug], activity_ids[activity], name, scoring, starts_at, ends_at),
            ).fetchone()[0]

            window_end = min(ends_at or now, now)
            window_secs = (window_end - starts_at).total_seconds()
            low, high, places = VALUE_RANGES[activity]
            for username in members[slug]:
                if rng.random() < 0.15:  # a few members sit some boards out
                    continue
                keenness = rng.uniform(0.5, 1.5)  # some people log a lot more
                for _ in range(max(1, round(rng.randint(2, 9) * keenness))):
                    value = round(min(high, rng.uniform(low, high) * keenness), places) or low
                    recorded_at = starts_at + timedelta(seconds=rng.uniform(0, window_secs))
                    x(
                        "INSERT INTO entries (leaderboard_id, user_id, value, recorded_at) "
                        "VALUES (%s, %s, %s, %s)",
                        (lb_id, user_ids[username], value, recorded_at),
                    )
                    entry_count += 1

        logger.info(
            "Added %d users, %d communities, %d activities, %d leaderboards, %d entries.",
            len(user_ids), len(community_ids), len(activity_ids), len(boards), entry_count,
        )


def clear() -> None:
    with get_connection(direct=True) as conn, conn.transaction():
        x = conn.execute
        # Deleting the communities cascades to their members, leaderboards and entries.
        communities = x(
            "DELETE FROM communities WHERE slug = ANY(%s)", ([c[0] for c in COMMUNITIES],)
        ).rowcount
        users = x("DELETE FROM users WHERE username = ANY(%s)", ([u[0] for u in USERS],)).rowcount
        # Only remove sample activities that no remaining leaderboard uses.
        activities = x(
            "DELETE FROM activities a WHERE a.name = ANY(%s) "
            "AND NOT EXISTS (SELECT 1 FROM leaderboards l WHERE l.activity_id = a.id)",
            ([a[0] for a in ACTIVITIES],),
        ).rowcount
        logger.info("Removed %d users, %d communities, %d activities (plus their "
                    "leaderboards and entries).", users, communities, activities)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clear", action="store_true", help="remove the sample data")
    args = parser.parse_args()
    clear() if args.clear else seed()
