from classroom.database import write_transaction
from classroom.protocol import integer_value
from classroom.seats import validate_seats
from classroom.session_store import RoundStore
from lesson.freeze import freeze_revision


def open_round(connection, payload):
    revision_id = integer_value(payload.get('revision_id'), 'revision_id')
    roster = validate_seats(payload.get('seats'))
    with write_transaction(connection):
        lesson = freeze_revision(connection, revision_id)
        record = RoundStore(connection).create(lesson, roster)
    return {'round_id': record.round_id, 'revision_id': record.revision_id, 'freeze_id': record.freeze_id}
