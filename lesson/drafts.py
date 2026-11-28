from classroom.database import write_transaction
from classroom.protocol import text_value
from lesson.hints import validate_hint_cards
from lesson.questions import validate_questions
from lesson.revisions import RevisionStore


def _validated_draft(payload):
    lesson_id = text_value(payload.get('lesson_id'), 'lesson_id')
    questions = validate_questions(payload.get('questions'))
    cards = validate_hint_cards(payload.get('cards'), questions)
    return lesson_id, questions, cards


def save_lesson(connection, payload):
    draft = _validated_draft(payload)
    with write_transaction(connection):
        revision = RevisionStore(connection).save(*draft)
    return {'revision_id': revision.revision_id}


def seed_sample_lesson(connection, payload):
    draft = _validated_draft(payload)
    with write_transaction(connection):
        revision = RevisionStore(connection).seed_once('rongqiao-evening-sample', *draft)
    return revision.revision_id
