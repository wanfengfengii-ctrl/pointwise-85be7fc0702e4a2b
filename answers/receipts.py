from dataclasses import dataclass

from classroom.protocol import ApiError, integer_value, text_value
from classroom.session_store import RoundStore


@dataclass(frozen=True)
class SubmissionReceipt:
    receipt_id: str
    round_id: int
    operation_id: str
    seat_id: str
    question_id: str
    choice: str
    category: str
    score: int

    def payload(self):
        return {
            'receipt_id': self.receipt_id, 'round_id': self.round_id,
            'operation_id': self.operation_id, 'seat_id': self.seat_id,
            'question_id': self.question_id, 'choice': self.choice,
            'category': self.category, 'score': self.score,
        }


@dataclass(frozen=True)
class SubmissionAttempt:
    round_id: int
    operation_id: str
    seat_id: str
    question_id: str
    choice: str
    receipt: SubmissionReceipt | None = None

    def parameters(self):
        return (self.round_id, self.operation_id, self.seat_id, self.question_id, self.choice)

    def result(self):
        if self.receipt is not None:
            return {'status': 'accepted', 'receipt': self.receipt.payload()}
        return {'status': 'pending', 'round_id': self.round_id, 'operation_id': self.operation_id}


def _from_row(row):
    parameters = tuple(row[key] for key in ('round_id', 'operation_id', 'seat_id', 'question_id', 'choice'))
    receipt = None
    if row['receipt_id'] is not None:
        receipt = SubmissionReceipt(row['receipt_id'], *parameters, row['category'], row['score'])
    return SubmissionAttempt(*parameters, receipt)


class SubmissionStore:
    def __init__(self, connection):
        self.connection = connection

    def get_attempt(self, operation_id):
        row = self.connection.execute(
            'SELECT * FROM submissions WHERE operation_id = ?', (operation_id,),
        ).fetchone()
        return None if row is None else _from_row(row)

    def save_pending(self, attempt):
        self.connection.execute(
            '''INSERT INTO submissions (round_id, operation_id, seat_id, question_id, choice)
               VALUES (?, ?, ?, ?, ?) ON CONFLICT(operation_id) DO NOTHING''',
            attempt.parameters(),
        )

    def accept(self, attempt, category, score):
        self.save_pending(attempt)
        self.connection.execute(
            '''UPDATE submissions SET receipt_id = ?, category = ?, score = ?
               WHERE operation_id = ? AND receipt_id IS NULL''',
            ('answer-' + attempt.operation_id, category, score, attempt.operation_id),
        )
        return self.get_attempt(attempt.operation_id)

    def accepted_for_slot(self, attempt):
        row = self.connection.execute(
            '''SELECT * FROM submissions WHERE round_id = ? AND seat_id = ? AND question_id = ?
               AND receipt_id IS NOT NULL''',
            (attempt.round_id, attempt.seat_id, attempt.question_id),
        ).fetchone()
        return None if row is None else _from_row(row).receipt

    def list_accepted(self, round_id):
        rows = self.connection.execute(
            'SELECT * FROM submissions WHERE round_id = ? AND receipt_id IS NOT NULL', (round_id,),
        )
        return tuple(_from_row(row).receipt for row in rows)

    def list_pending(self, round_id):
        rows = self.connection.execute(
            '''SELECT pending.* FROM submissions AS pending
               WHERE pending.round_id = ? AND pending.receipt_id IS NULL AND NOT EXISTS (
                   SELECT 1 FROM submissions AS accepted
                   WHERE accepted.round_id = pending.round_id AND accepted.seat_id = pending.seat_id
                     AND accepted.question_id = pending.question_id AND accepted.receipt_id IS NOT NULL
               ) ORDER BY pending.operation_id''',
            (round_id,),
        )
        return tuple(_from_row(row) for row in rows)


def duplicate_answer():
    return ApiError(409, 'duplicate_answer', 'this seat already has an accepted answer for this question')


def lookup(connection, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    operation_id = text_value(payload.get('operation_id'), 'operation_id')
    RoundStore(connection).get(round_id)
    store = SubmissionStore(connection)
    attempt = store.get_attempt(operation_id)
    if attempt is None:
        raise ApiError(404, 'unknown_operation', f'unknown answer operation {operation_id}')
    if attempt.round_id != round_id:
        raise ApiError(409, 'operation_conflict', 'answer operation belongs to another round')
    if attempt.receipt is None:
        accepted = store.accepted_for_slot(attempt)
        if accepted is not None and accepted.operation_id != attempt.operation_id:
            raise duplicate_answer()
        if accepted is not None:
            return {'status': 'accepted', 'receipt': accepted.payload()}
    return attempt.result()
