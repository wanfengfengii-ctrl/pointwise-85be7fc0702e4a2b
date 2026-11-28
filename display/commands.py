from classroom.database import write_transaction
from classroom.protocol import ApiError, integer_value, text_value
from classroom.session_store import RoundStore
from display.delivery import deliver_hint, read_delivery_outcome
from display.receipts import DisplayReceipt, DisplayReceiptStore
from display.screen import ScreenState


def _shown(event):
    return {'status': 'shown', 'event': event.payload()}


def show(connection, screen_url, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    operation_id = text_value(payload.get('operation_id'), 'operation_id')
    card_id = text_value(payload.get('card_id'), 'card_id')
    receipts = DisplayReceiptStore(connection)
    rounds = RoundStore(connection)
    with write_transaction(connection):
        original = receipts.get(operation_id)
        if original is not None:
            if (original.round_id, original.card_id) != (round_id, card_id):
                raise ApiError(409, 'operation_conflict', 'show operation parameters changed')
            if original.event is not None:
                return _shown(original.event)
        record = rounds.get(round_id)
        record.require_open()
        card = record.lesson(connection).card(card_id)
        if original is None:
            receipts.record_intent(DisplayReceipt(operation_id, round_id, card_id))

    outcome = deliver_hint(screen_url, round_id, operation_id, card)
    if outcome.event is None:
        return {'status': 'pending', 'round_id': round_id, 'operation_id': operation_id}
    with write_transaction(connection):
        receipts.record_outcome(outcome.event)
    return _shown(outcome.event)


def query_screen(connection, screen_url, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    RoundStore(connection).get(round_id)
    outcome = read_delivery_outcome(screen_url, round_id)
    if outcome.status == 'pending':
        return {'status': 'pending', 'round_id': round_id}
    return ScreenState(round_id, outcome.events).payload()
