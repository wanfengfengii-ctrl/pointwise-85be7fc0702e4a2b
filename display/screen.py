from dataclasses import dataclass

from classroom.database import write_transaction
from classroom.protocol import ApiError, integer_value, text_value
from display.history import DisplayEvent, DisplayHistory
from lesson.hints import HintCard


@dataclass(frozen=True)
class ScreenState:
    round_id: int
    events: tuple[DisplayEvent, ...]

    def payload(self):
        events = [event.payload() for event in self.events]
        return {'round_id': self.round_id, 'events': events, 'current': events[-1] if events else None}


def find_screen_operation(connection, operation_id):
    return DisplayHistory(connection).find_operation(operation_id)


def _fence_active(connection, round_id):
    row = connection.execute(
        'SELECT 1 FROM display_fences WHERE round_id = ? LIMIT 1', (round_id,),
    ).fetchone()
    return row is not None


def publish_screen(connection, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    operation_id = text_value(payload.get('operation_id'), 'operation_id')
    if 'epoch' in payload:
        integer_value(payload['epoch'], 'epoch', minimum=0)
    card = HintCard.from_payload(payload.get('card'))
    with write_transaction(connection):
        original = find_screen_operation(connection, operation_id)
        if original is not None:
            if original.round_id != round_id or original.card != card:
                raise ApiError(409, 'operation_conflict', 'screen operation parameters changed')
            return {'status': 'shown', 'event': original.payload()}
        if _fence_active(connection, round_id):
            # An answer has been confirmed as processable but is not accepted yet;
            # an already queued delivery must not reach the screen before that
            # acceptance. The caller keeps the original card number for a retry.
            return {'status': 'pending'}
        event = DisplayHistory(connection).append(round_id, operation_id, card)
        return {'status': 'shown', 'event': event.payload()}


def read_screen(connection, round_id, *, cut_token=None):
    history = DisplayHistory(connection)
    if cut_token is None:
        return ScreenState(round_id, history.list_round(round_id))
    with write_transaction(connection):
        connection.execute(
            'INSERT OR IGNORE INTO display_fences (round_id, token) VALUES (?, ?)',
            (round_id, cut_token),
        )
        return ScreenState(round_id, history.list_round(round_id))


def release_screen(connection, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    token = text_value(payload.get('token'), 'token')
    with write_transaction(connection):
        connection.execute(
            'DELETE FROM display_fences WHERE round_id = ? AND token = ?', (round_id, token),
        )
    return {'status': 'released'}
