CREATE TABLE IF NOT EXISTS lesson_revisions (
    revision_id INTEGER PRIMARY KEY,
    lesson_id TEXT NOT NULL,
    questions_json TEXT NOT NULL,
    cards_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sample_installations (
    sample_key TEXT PRIMARY KEY,
    revision_id INTEGER NOT NULL REFERENCES lesson_revisions(revision_id)
);
CREATE TABLE IF NOT EXISTS rounds (
    round_id INTEGER PRIMARY KEY,
    revision_id INTEGER NOT NULL REFERENCES lesson_revisions(revision_id),
    freeze_id TEXT NOT NULL,
    review_id TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS round_seats (
    round_id INTEGER NOT NULL REFERENCES rounds(round_id),
    position INTEGER NOT NULL,
    seat_id TEXT NOT NULL,
    PRIMARY KEY (round_id, position),
    UNIQUE (round_id, seat_id)
);
CREATE TABLE IF NOT EXISTS display_receipts (
    operation_id TEXT PRIMARY KEY,
    round_id INTEGER NOT NULL REFERENCES rounds(round_id),
    card_id TEXT NOT NULL,
    event_json TEXT
);
CREATE INDEX IF NOT EXISTS display_receipt_round ON display_receipts(round_id);
CREATE TABLE IF NOT EXISTS submissions (
    operation_id TEXT PRIMARY KEY,
    round_id INTEGER NOT NULL,
    seat_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    choice TEXT NOT NULL,
    receipt_id TEXT UNIQUE,
    category TEXT,
    score INTEGER,
    FOREIGN KEY (round_id, seat_id) REFERENCES round_seats(round_id, seat_id),
    CHECK ((receipt_id IS NULL AND category IS NULL AND score IS NULL) OR
           (receipt_id IS NOT NULL AND category IS NOT NULL AND
            category IN ('independent', 'hinted') AND score IS NOT NULL AND score IN (0, 1)))
);
CREATE UNIQUE INDEX IF NOT EXISTS accepted_seat_question
    ON submissions(round_id, seat_id, question_id) WHERE receipt_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS submission_round ON submissions(round_id);
CREATE TABLE IF NOT EXISTS reviews (
    review_id TEXT PRIMARY KEY,
    round_id INTEGER NOT NULL UNIQUE REFERENCES rounds(round_id),
    payload_json TEXT NOT NULL
);

-- SCREEN DATABASE
CREATE TABLE IF NOT EXISTS display_events (
    round_id INTEGER NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    operation_id TEXT NOT NULL UNIQUE,
    card_id TEXT NOT NULL,
    text TEXT NOT NULL,
    constraints_json TEXT NOT NULL,
    PRIMARY KEY (round_id, sequence)
);
-- Admission fences hold queued deliveries back while the screen has confirmed
-- an answer can be handled but that answer is not yet formally accepted.
-- They are transient: a restart clears them so the original card number can be
-- handled again.
CREATE TABLE IF NOT EXISTS display_fences (
    round_id INTEGER NOT NULL,
    token TEXT NOT NULL,
    PRIMARY KEY (round_id, token)
);
DELETE FROM display_fences;
