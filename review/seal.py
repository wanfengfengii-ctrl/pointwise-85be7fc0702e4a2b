from dataclasses import dataclass

from answers.receipts import SubmissionStore
from classroom.protocol import canonical_json
from display.receipts import DisplayReceiptStore
from review.display_timeline import build_display_timeline
from review.results import group_question_results


@dataclass(frozen=True)
class ReviewSnapshot:
    review_id: str
    round_id: int
    revision_id: int
    freeze_id: str
    seats: tuple[str, ...]
    display_timeline: list[dict]
    questions: list[dict]

    def payload(self):
        return {
            'review_id': self.review_id, 'round_id': self.round_id,
            'revision_id': self.revision_id, 'freeze_id': self.freeze_id,
            'seats': list(self.seats), 'display_timeline': self.display_timeline,
            'questions': self.questions,
        }


def prepare_review(connection, round_record, screen_outcome):
    round_id = round_record.round_id
    displays = DisplayReceiptStore(connection)
    answers = SubmissionStore(connection)
    if answers.list_pending(round_id):
        return None, 'pending_answers'
    unresolved = displays.list_unresolved(round_id)
    if unresolved:
        observed = {} if screen_outcome is None else {
            event.operation_id: event for event in screen_outcome.events
        }
        for receipt in unresolved:
            event = observed.get(receipt.operation_id)
            if event is None or (event.round_id, event.card.card_id) != (round_id, receipt.card_id):
                return None, 'pending_display'
        for receipt in unresolved:
            displays.record_outcome(observed[receipt.operation_id])
    lesson = round_record.lesson(connection)
    return ReviewSnapshot(
        f'review-{round_id}', round_id, lesson.revision_id, round_record.freeze_id,
        round_record.roster.seats,
        build_display_timeline(displays.confirmed_events(round_id)),
        group_question_results(lesson, round_record.roster, answers.list_accepted(round_id)),
    ), None


def seal_review(connection, snapshot):
    connection.execute(
        'INSERT INTO reviews (review_id, round_id, payload_json) VALUES (?, ?, ?)',
        (snapshot.review_id, snapshot.round_id, canonical_json(snapshot.payload())),
    )
    return snapshot.review_id
