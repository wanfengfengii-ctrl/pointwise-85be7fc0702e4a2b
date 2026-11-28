from classroom.database import write_transaction
from classroom.protocol import integer_value
from classroom.session_store import RoundStore
from display.delivery import read_delivery_outcome
from display.receipts import DisplayReceiptStore
from review.seal import prepare_review, seal_review


def _closed(round_id, review_id):
    return {'status': 'closed', 'round_id': round_id, 'review_id': review_id}


def close_round(connection, screen_url, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    rounds = RoundStore(connection)
    record = rounds.get(round_id)
    if record.review_id is not None:
        return _closed(round_id, record.review_id)
    screen_outcome = None
    if DisplayReceiptStore(connection).list_unresolved(round_id):
        screen_outcome = read_delivery_outcome(screen_url, round_id)
    with write_transaction(connection):
        record = rounds.get(round_id)
        if record.review_id is not None:
            return _closed(round_id, record.review_id)
        snapshot, reason = prepare_review(connection, record, screen_outcome)
        if snapshot is None:
            return {'status': 'pending', 'round_id': round_id, 'reason': reason}
        review_id = seal_review(connection, snapshot)
        rounds.record_close(round_id, review_id)
        return _closed(round_id, review_id)
