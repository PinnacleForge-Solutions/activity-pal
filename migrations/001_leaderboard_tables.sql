-- Core tables for community activity leaderboards.

-- People who log activities.
CREATE TABLE users (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username     TEXT NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9_]{3,30}$'),
    display_name TEXT NOT NULL CHECK (length(display_name) BETWEEN 1 AND 60),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Local groups that compete together (a neighbourhood, club, school, ...).
CREATE TABLE communities (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    slug       TEXT NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9-]{3,60}$'),
    location   TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE community_members (
    community_id BIGINT NOT NULL REFERENCES communities (id) ON DELETE CASCADE,
    user_id      BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    role         TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
    joined_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (community_id, user_id)
);
CREATE INDEX community_members_user_id_idx ON community_members (user_id);

-- Kinds of activity people can compete in, with the unit they're measured in.
CREATE TABLE activities (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE CHECK (length(name) BETWEEN 1 AND 60),
    unit       TEXT NOT NULL CHECK (length(unit) BETWEEN 1 AND 20),  -- e.g. km, steps, reps, minutes
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A competition: one activity, within one community, over a time window.
-- scoring 'sum' = total of all entries (e.g. km run this month);
-- scoring 'max' = best single entry (e.g. longest plank).
CREATE TABLE leaderboards (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    community_id BIGINT NOT NULL REFERENCES communities (id) ON DELETE CASCADE,
    activity_id  BIGINT NOT NULL REFERENCES activities (id) ON DELETE RESTRICT,
    name         TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    scoring      TEXT NOT NULL DEFAULT 'sum' CHECK (scoring IN ('sum', 'max')),
    starts_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    ends_at      TIMESTAMPTZ,  -- NULL = runs indefinitely
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (ends_at IS NULL OR ends_at > starts_at)
);
CREATE INDEX leaderboards_community_id_idx ON leaderboards (community_id);

-- One logged effort by a user on a leaderboard.
CREATE TABLE entries (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    leaderboard_id BIGINT NOT NULL REFERENCES leaderboards (id) ON DELETE CASCADE,
    user_id        BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    value          NUMERIC(12, 2) NOT NULL CHECK (value > 0),
    note           TEXT,
    recorded_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX entries_leaderboard_user_idx ON entries (leaderboard_id, user_id);

-- Ranked standings for every leaderboard. Only entries recorded inside the
-- leaderboard's time window count. Ties share a rank.
CREATE VIEW leaderboard_standings AS
SELECT
    l.id           AS leaderboard_id,
    u.id           AS user_id,
    u.username,
    u.display_name,
    CASE l.scoring WHEN 'max' THEN max(e.value) ELSE sum(e.value) END AS score,
    count(*)       AS entry_count,
    max(e.recorded_at) AS last_entry_at,
    rank() OVER (
        PARTITION BY l.id
        ORDER BY CASE l.scoring WHEN 'max' THEN max(e.value) ELSE sum(e.value) END DESC
    ) AS rank
FROM entries e
JOIN leaderboards l ON l.id = e.leaderboard_id
JOIN users u ON u.id = e.user_id
WHERE e.recorded_at >= l.starts_at
  AND (l.ends_at IS NULL OR e.recorded_at < l.ends_at)
GROUP BY l.id, l.scoring, u.id, u.username, u.display_name;
