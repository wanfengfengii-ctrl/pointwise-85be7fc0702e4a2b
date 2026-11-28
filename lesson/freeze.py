from dataclasses import dataclass
from hashlib import sha256

from classroom.protocol import ApiError, canonical_json
from lesson.hints import HintCard
from lesson.questions import Question
from lesson.revisions import RevisionStore


@dataclass(frozen=True)
class FrozenLesson:
    revision_id: int
    freeze_id: str
    questions: tuple[Question, ...]
    cards: tuple[HintCard, ...]

    def question(self, question_id):
        for question in self.questions:
            if question.question_id == question_id:
                return question
        raise ApiError(404, 'unknown_question', f'unknown question {question_id}')

    def card(self, card_id):
        for card in self.cards:
            if card.card_id == card_id:
                return card
        raise ApiError(404, 'unknown_card', f'unknown card {card_id}')


def freeze_revision(connection, revision_id):
    revision = RevisionStore(connection).get(revision_id)
    content = canonical_json(revision.payload()).encode('utf-8')
    return FrozenLesson(revision_id, sha256(content).hexdigest(), revision.questions, revision.cards)
