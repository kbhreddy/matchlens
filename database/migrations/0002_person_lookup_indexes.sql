-- Per-team and per-player lookups must not scan every match's events.
CREATE INDEX events_team_player ON events (team_id, player_id);
CREATE INDEX passes_recipient ON passes (recipient_id);
CREATE INDEX substitutions_player_on ON substitutions (player_on_id);
