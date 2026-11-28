import json
from dataclasses import dataclass

from classroom.protocol import ApiError, canonical_json
from lesson.hints import HintCard
from lesson.questions import Question


@dataclass(frozen=True)
class LessonRevision:
    revision_id: int
    lesson_id: str
    questions: tuple[Question, ...]
    cards: tuple[HintCard, ...]

    def payload(self):
        return {
            'revision_id': self.revision_id,
            'lesson_id': self.lesson_id,
            'questions': [question.payload() for question in self.questions],
            'cards': [card.payload() for card in self.cards],
        }


class RevisionStore:
    def __init__(self, connection):
        self.connection = connection

    def save(self, lesson_id, questions, cards):
        cursor = self.connection.execute(
            'INSERT INTO lesson_revisions (lesson_id, questions_json, cards_json) VALUES (?, ?, ?)',
            (lesson_id, canonical_json([question.payload() for question in questions]),
             canonical_json([card.payload() for card in cards])),
        )
        return LessonRevision(cursor.lastrowid, lesson_id, questions, cards)

    def get(self, revision_id):
        row = self.connection.execute(
            'SELECT * FROM lesson_revisions WHERE revision_id = ?', (revision_id,),
        ).fetchone()
        if row is None:
            raise ApiError(404, 'unknown_revision', f'unknown revision {revision_id}')
        return LessonRevision(
            row['revision_id'], row['lesson_id'],
            tuple(Question(item['question_id'], item['prompt'], tuple(item['options']), item['answer'])
                  for item in json.loads(row['questions_json'])),
            tuple(HintCard.from_payload(item) for item in json.loads(row['cards_json'])),
        )

    def seed_once(self, sample_key, lesson_id, questions, cards):
        row = self.connection.execute(
            'SELECT revision_id FROM sample_installations WHERE sample_key = ?', (sample_key,),
        ).fetchone()
        if row is not None:
            return self.get(row['revision_id'])
        revision = self.save(lesson_id, questions, cards)
        self.connection.execute(
            'INSERT INTO sample_installations (sample_key, revision_id) VALUES (?, ?)',
            (sample_key, revision.revision_id),
        )
        return revision
