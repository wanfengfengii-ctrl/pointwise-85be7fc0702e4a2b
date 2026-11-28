import json
from dataclasses import dataclass

from classroom.protocol import canonical_json
from display.history import DisplayEvent


@dataclass(frozen=True)
class DisplayReceipt:
    operation_id: str
    round_id: int
    card_id: str
    event: DisplayEvent | None = None


def _from_row(row):
    raw = row['event_json']
    event = DisplayEvent.from_payload(json.loads(raw)) if raw is not None else None
    return DisplayReceipt(row['operation_id'], row['round_id'], row['card_id'], event)


class DisplayReceiptStore:
    def __init__(self, connection):
        self.connection = connection

    def get(self, operation_id):
        row = self.connection.execute(
            'SELECT * FROM display_receipts WHERE operation_id = ?', (operation_id,),
        ).fetchone()
        return None if row is None else _from_row(row)

    def record_intent(self, receipt):
        self.connection.execute(
            'INSERT INTO display_receipts (operation_id, round_id, card_id) VALUES (?, ?, ?)',
            (receipt.operation_id, receipt.round_id, receipt.card_id),
        )

    def record_outcome(self, event):
        self.connection.execute(
            '''UPDATE display_receipts SET event_json = ?
               WHERE operation_id = ? AND round_id = ? AND card_id = ? AND event_json IS NULL''',
            (canonical_json(event.payload()), event.operation_id, event.round_id, event.card.card_id),
        )

    def record_observed(self, round_id, events):
        # Screen-confirmed events are authoritative. Fill in any intent whose
        # classroom reply was lost and ignore events already recorded.
        for event in events:
            if event.round_id != round_id:
                continue
            self.connection.execute(
                '''UPDATE display_receipts SET event_json = ?
                   WHERE operation_id = ? AND round_id = ? AND card_id = ? AND event_json IS NULL''',
                (canonical_json(event.payload()), event.operation_id, round_id, event.card.card_id),
            )

    def list_unresolved(self, round_id):
        rows = self.connection.execute(
            'SELECT * FROM display_receipts WHERE round_id = ? AND event_json IS NULL', (round_id,),
        )
        return tuple(_from_row(row) for row in rows)

    def confirmed_events(self, round_id):
        rows = self.connection.execute(
            'SELECT * FROM display_receipts WHERE round_id = ? AND event_json IS NOT NULL', (round_id,),
        )
        return tuple(sorted((_from_row(row).event for row in rows), key=lambda event: event.sequence))
