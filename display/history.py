import json
from dataclasses import dataclass

from classroom.protocol import canonical_json
from lesson.hints import HintCard


@dataclass(frozen=True)
class DisplayEvent:
    round_id: int
    sequence: int
    operation_id: str
    card: HintCard

    def payload(self):
        return {
            'round_id': self.round_id,
            'sequence': self.sequence,
            'operation_id': self.operation_id,
            **self.card.payload(),
        }

    @classmethod
    def from_payload(cls, payload):
        return cls(payload['round_id'], payload['sequence'], payload['operation_id'],
                   HintCard.from_payload(payload))


def _from_row(row):
    return DisplayEvent.from_payload({**dict(row), 'constraints': json.loads(row['constraints_json'])})


class DisplayHistory:
    def __init__(self, connection):
        self.connection = connection

    def append(self, round_id, operation_id, card):
        row = self.connection.execute(
            'SELECT COALESCE(MAX(sequence), 0) + 1 FROM display_events WHERE round_id = ?', (round_id,),
        ).fetchone()
        event = DisplayEvent(round_id, row[0], operation_id, card)
        self.connection.execute(
            'INSERT INTO display_events VALUES (?, ?, ?, ?, ?, ?)',
            (round_id, event.sequence, operation_id, card.card_id, card.text,
             canonical_json(card.payload()['constraints'])),
        )
        return event

    def find_operation(self, operation_id):
        row = self.connection.execute(
            'SELECT * FROM display_events WHERE operation_id = ?', (operation_id,),
        ).fetchone()
        return None if row is None else _from_row(row)

    def list_round(self, round_id):
        rows = self.connection.execute(
            'SELECT * FROM display_events WHERE round_id = ? ORDER BY sequence', (round_id,),
        )
        return tuple(_from_row(row) for row in rows)
