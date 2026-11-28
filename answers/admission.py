from answers.eligibility import classify_answer, possible_categories
from answers.receipts import SubmissionAttempt, SubmissionStore, duplicate_answer
from answers.scoring import score_answer
from classroom.database import write_transaction
from classroom.protocol import ApiError, integer_value, text_value
from classroom.session_store import RoundStore
from display.delivery import read_delivery_outcome
from display.receipts import DisplayReceiptStore


def _attempt(payload):
    return SubmissionAttempt(
        integer_value(payload.get('round_id'), 'round_id'),
        text_value(payload.get('operation_id'), 'operation_id'),
        text_value(payload.get('seat_id'), 'seat_id'),
        text_value(payload.get('question_id'), 'question_id'),
        text_value(payload.get('choice'), 'choice'),
    )


def _accept(submissions, attempt, question, category):
    return submissions.accept(attempt, category, score_answer(question, attempt.choice)).result()


def submit(connection, screen_url, payload):
    attempt = _attempt(payload)
    rounds = RoundStore(connection)
    submissions = SubmissionStore(connection)
    displays = DisplayReceiptStore(connection)

    with write_transaction(connection):
        original = submissions.get_attempt(attempt.operation_id)
        if original is not None:
            if original.parameters() != attempt.parameters():
                raise ApiError(409, 'operation_conflict', 'answer operation parameters changed')
            if original.receipt is not None:
                return original.result()
        record = rounds.get(attempt.round_id)
        record.require_open()
        if not record.roster.contains(attempt.seat_id):
            raise ApiError(404, 'unknown_seat', f'unknown seat {attempt.seat_id}')
        lesson = record.lesson(connection)
        question = lesson.question(attempt.question_id)
        if not question.contains_option(attempt.choice):
            raise ApiError(400, 'invalid_choice', 'choice is outside the original options')
        if submissions.accepted_for_slot(attempt) is not None:
            raise duplicate_answer()
        confirmed = displays.confirmed_events(attempt.round_id)
        categories = possible_categories(
            question,
            (event.card for event in confirmed),
            (lesson.card(intent.card_id) for intent in displays.list_unresolved(attempt.round_id)),
        )
        if len(categories) == 1:
            return _accept(submissions, attempt, question, next(iter(categories)))
        submissions.save_pending(attempt)

    snapshot = read_delivery_outcome(screen_url, attempt.round_id, for_admission=True)
    with write_transaction(connection):
        latest = submissions.get_attempt(attempt.operation_id)
        if latest.receipt is not None:
            return latest.result()
        if submissions.accepted_for_slot(attempt) is None:
            if snapshot.status == 'observed':
                category = classify_answer(question, (event.card for event in confirmed))
                return _accept(submissions, attempt, question, category)
            return latest.result()
    raise duplicate_answer()
