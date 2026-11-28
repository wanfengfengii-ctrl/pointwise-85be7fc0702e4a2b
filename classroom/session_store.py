from dataclasses import dataclass

from classroom.protocol import ApiError
from classroom.seats import SeatRoster
from lesson.freeze import freeze_revision


@dataclass(frozen=True)
class RoundRecord:
    round_id: int
    revision_id: int
    freeze_id: str
    roster: SeatRoster
    review_id: str | None

    def require_open(self):
        if self.review_id is not None:
            raise ApiError(409, 'round_closed', f'round {self.round_id} is closed')

    def lesson(self, connection):
        return freeze_revision(connection, self.revision_id)


class RoundStore:
    def __init__(self, connection):
        self.connection = connection

    def create(self, lesson, roster):
        cursor = self.connection.execute(
            'INSERT INTO rounds (revision_id, freeze_id) VALUES (?, ?)',
            (lesson.revision_id, lesson.freeze_id),
        )
        round_id = cursor.lastrowid
        self.connection.executemany(
            'INSERT INTO round_seats (round_id, position, seat_id) VALUES (?, ?, ?)',
            ((round_id, position, seat_id) for position, seat_id in enumerate(roster.seats)),
        )
        return RoundRecord(round_id, lesson.revision_id, lesson.freeze_id, roster, None)

    def get(self, round_id):
        rows = self.connection.execute(
            '''SELECT r.*, s.seat_id FROM rounds AS r JOIN round_seats AS s USING (round_id)
               WHERE r.round_id = ? ORDER BY s.position''',
            (round_id,),
        ).fetchall()
        if not rows:
            raise ApiError(404, 'unknown_round', f'unknown round {round_id}')
        row = rows[0]
        roster = SeatRoster(tuple(seat['seat_id'] for seat in rows))
        return RoundRecord(round_id, row['revision_id'], row['freeze_id'], roster,
                           row['review_id'])

    def record_close(self, round_id, review_id):
        self.connection.execute(
            'UPDATE rounds SET review_id = ? WHERE round_id = ? AND review_id IS NULL',
            (review_id, round_id),
        )
