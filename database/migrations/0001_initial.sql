-- MatchLens schema version 1.
-- Written in the SQL subset shared with PostgreSQL. The one translation a port
-- needs: "id INTEGER PRIMARY KEY" becomes an identity column.
-- Booleans are INTEGER 0/1. NULL always means unknown or not recorded.

CREATE TABLE sources (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,            -- 'statsbomb', 'dfl-idsse', 'synthetic'
    name TEXT NOT NULL,
    is_synthetic INTEGER NOT NULL CHECK (is_synthetic IN (0, 1)),
    attribution TEXT NOT NULL
);

-- Provider IDs are only unique within one source (the synthetic demos reuse
-- real StatsBomb competition and season numbers).
CREATE TABLE competitions (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources (id),
    source_ref TEXT NOT NULL,
    name TEXT NOT NULL,
    country TEXT,
    UNIQUE (source_id, source_ref)
);

CREATE TABLE seasons (
    id INTEGER PRIMARY KEY,
    competition_id INTEGER NOT NULL REFERENCES competitions (id),
    source_ref TEXT NOT NULL,
    name TEXT NOT NULL,
    UNIQUE (competition_id, source_ref)
);

CREATE TABLE teams (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources (id),
    source_ref TEXT NOT NULL,
    name TEXT NOT NULL,
    UNIQUE (source_id, source_ref)
);

CREATE TABLE players (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources (id),
    source_ref TEXT NOT NULL,
    name TEXT,
    UNIQUE (source_id, source_ref)
);

CREATE TABLE matches (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources (id),
    source_ref TEXT NOT NULL,
    season_id INTEGER NOT NULL REFERENCES seasons (id),
    match_date TEXT NOT NULL,            -- ISO 8601 date
    home_team_id INTEGER NOT NULL REFERENCES teams (id),
    away_team_id INTEGER NOT NULL REFERENCES teams (id),
    home_score INTEGER CHECK (home_score >= 0),   -- official score
    away_score INTEGER CHECK (away_score >= 0),
    event_coverage TEXT NOT NULL
        CHECK (event_coverage IN ('bounded', 'partial', 'unavailable', 'not_imported')),
    lineup_coverage TEXT NOT NULL
        CHECK (lineup_coverage IN ('matchday_squad', 'starters_and_used_substitutes',
                                   'partial', 'unavailable')),
    source_event_count INTEGER,          -- NULL when events were not imported
    shootout_events INTEGER,
    content_hash TEXT NOT NULL,          -- input snapshot + importer version
    imported_at TEXT NOT NULL,           -- ISO 8601 UTC
    UNIQUE (source_id, source_ref),
    CHECK (home_team_id <> away_team_id)
);

CREATE TABLE lineups (
    match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
    player_id INTEGER NOT NULL REFERENCES players (id),
    team_id INTEGER NOT NULL REFERENCES teams (id),
    shirt_number INTEGER,
    position TEXT,                       -- provider position name or code
    starter INTEGER NOT NULL CHECK (starter IN (0, 1)),
    PRIMARY KEY (match_id, player_id)
);

CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
    source_ref TEXT NOT NULL,            -- provider event ID
    sequence INTEGER NOT NULL,           -- zero-based position in the source file
    source_index INTEGER,
    period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 5),  -- 5 = shootout
    minute INTEGER,
    second INTEGER,
    clock TEXT,                          -- provider timestamp within the period
    team_id INTEGER REFERENCES teams (id),
    player_id INTEGER REFERENCES players (id),
    type TEXT NOT NULL,
    subtype TEXT,
    outcome TEXT,
    x REAL,                              -- provider event coordinates
    y REAL,
    UNIQUE (match_id, source_ref),
    UNIQUE (match_id, sequence)
);

-- Periods 1-4 only, matching analysis.analyze_match.
CREATE TABLE shots (
    event_id INTEGER PRIMARY KEY REFERENCES events (id) ON DELETE CASCADE,
    outcome TEXT NOT NULL,
    xg REAL CHECK (xg >= 0 AND xg <= 1), -- NULL = provider gave no value
    on_target INTEGER CHECK (on_target IN (0, 1))  -- NULL = outcome not classified
);

-- Periods 1-4 only, matching passing.analyze_passes.
CREATE TABLE passes (
    event_id INTEGER PRIMARY KEY REFERENCES events (id) ON DELETE CASCADE,
    recipient_id INTEGER REFERENCES players (id),
    outcome TEXT,                        -- NULL with completed = 1 means complete
    completed INTEGER CHECK (completed IN (0, 1)),  -- NULL = unknown result
    end_x REAL,
    end_y REAL,
    goal_assist INTEGER NOT NULL CHECK (goal_assist IN (0, 1)),
    shot_assist INTEGER NOT NULL CHECK (shot_assist IN (0, 1))
);

-- One row per source record that names a card, including linked duplicates
-- (which have no card credit and are therefore not counted).
CREATE TABLE cards (
    event_id INTEGER PRIMARY KEY REFERENCES events (id) ON DELETE CASCADE,
    card TEXT NOT NULL,
    staff_ref TEXT,
    staff_name TEXT,
    duplicate_of TEXT                    -- provider event ID of the counted record
);

-- events.player_id is the player leaving.
CREATE TABLE substitutions (
    event_id INTEGER PRIMARY KEY REFERENCES events (id) ON DELETE CASCADE,
    player_on_id INTEGER REFERENCES players (id)
);

-- Statistic attribution exactly as football_events.analyze_events decides it.
-- Totals are counts of these rows where is_staff = 0.
CREATE TABLE event_credits (
    event_id INTEGER NOT NULL REFERENCES events (id) ON DELETE CASCADE,
    metric TEXT NOT NULL,
    player_id INTEGER REFERENCES players (id),  -- NULL = unattributed
    is_staff INTEGER NOT NULL DEFAULT 0 CHECK (is_staff IN (0, 1)),
    PRIMARY KEY (event_id, metric)
);

-- References to tracking files. Frames are never stored in the database.
CREATE TABLE tracking_sequences (
    id INTEGER PRIMARY KEY,
    match_id INTEGER NOT NULL REFERENCES matches (id) ON DELETE CASCADE,
    adapter TEXT NOT NULL CHECK (adapter IN ('synthetic_json', 'dfl_idsse')),
    period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 4),
    sample_rate_hz REAL,
    frame_count INTEGER NOT NULL CHECK (frame_count > 0),
    duration_us BIGINT NOT NULL CHECK (duration_us > 0),  -- first sample to end of last
    pitch_length REAL NOT NULL,
    pitch_width REAL NOT NULL,
    -- Relative POSIX path. synthetic_json: a file under the project root.
    -- dfl_idsse: a directory under the data root. Never absolute.
    location TEXT NOT NULL,
    checksum TEXT NOT NULL,              -- SHA-256 of the position file
    UNIQUE (match_id, period)
);

CREATE INDEX matches_season ON matches (season_id);
CREATE INDEX matches_home ON matches (home_team_id);
CREATE INDEX matches_away ON matches (away_team_id);
CREATE INDEX matches_date ON matches (match_date);
CREATE INDEX lineups_team ON lineups (team_id);
CREATE INDEX lineups_player ON lineups (player_id);
CREATE INDEX events_match_type ON events (match_id, type);
CREATE INDEX events_match_team ON events (match_id, team_id);
CREATE INDEX events_player ON events (player_id);
CREATE INDEX event_credits_player ON event_credits (player_id);
