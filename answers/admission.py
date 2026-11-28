from answers.eligibility import classify_answer, possible_categories
from answers.receipts import SubmissionAttempt, SubmissionStore, duplicate_answer
from answers.scoring import score_answer
from classroom.database import write_transaction
from classroom.protocol import ApiError, integer_value, text_value
from classroom.session_store import RoundStore
from display.delivery import read_delivery_outcome, release_admission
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


def _settle_fence(screen_url, attempt):
    """Lift this operation's admission fence once its answer is settled.

    The screen fences queued deliveries under the cutting operation's id. Once
    that answer is accepted (or can never be accepted) its fence is no longer
    needed; other pending answers keep their own fences.
    """
    release_admission(screen_url, attempt.round_id, attempt.operation_id)


def submit(connection, screen_url, payload):
    attempt = _attempt(payload)
    rounds = RoundStore(connection)
    submissions = SubmissionStore(connection)
    displays = DisplayReceiptStore(connection)
    was_pending = False

    with write_transaction(connection):
        original = submissions.get_attempt(attempt.operation_id)
        if original is not None:
            if original.parameters() != attempt.parameters():
                raise ApiError(409, 'operation_conflict', 'answer operation parameters changed')
            if original.receipt is not None:
                return original.result()
            was_pending = True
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
            accepted = _accept(submissions, attempt, question, next(iter(categories)))
        else:
            accepted = None
            submissions.save_pending(attempt)

    if accepted is not None:
        if was_pending:
            # An earlier attempt of this operation cut the screen and fenced
            # queued deliveries; the answer is now accepted so lift that fence.
            release_admission(screen_url, attempt.round_id, attempt.operation_id)
        return accepted

    snapshot = read_delivery_outcome(
        screen_url, attempt.round_id, for_admission=True, token=attempt.operation_id,
    )
    crossed_screen = snapshot.status == 'observed'
    try:
        with write_transaction(connection):
            latest = submissions.get_attempt(attempt.operation_id)
            if latest.receipt is not None:
                return latest.result()
            if submissions.accepted_for_slot(attempt) is not None:
                raise duplicate_answer()
            if not crossed_screen:
                return latest.result()
            # The screen is authoritative: every event it reports was actually
            # shown before this answer, including deliveries whose classroom
            # reply was lost. Reconcile those receipts and classify from them.
            observed = tuple(snapshot.events)
            displays.record_observed(attempt.round_id, observed)
            category = classify_answer(question, (event.card for event in observed))
            return _accept(submissions, attempt, question, category)
    finally:
        # A cut - even one whose reply was lost - may have fenced queued
        # deliveries. Keep the fence only while this answer is still open and
        # could yet be accepted; otherwise lift it so the original card number
        # can be handled again right away.
        with write_transaction(connection):
            latest = submissions.get_attempt(attempt.operation_id)
            open_again = latest is not None and latest.receipt is None and (
                submissions.accepted_for_slot(attempt) is None)
        if not open_again:
            _settle_fence(screen_url, attempt)
