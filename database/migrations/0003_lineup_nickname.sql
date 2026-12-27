-- Provider nicknames can vary by match. Keep the player's recorded name intact.
ALTER TABLE lineups ADD COLUMN nickname TEXT;
