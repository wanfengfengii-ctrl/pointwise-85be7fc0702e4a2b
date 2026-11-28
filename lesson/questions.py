from dataclasses import dataclass

from classroom.protocol import ApiError, distinct_text, list_value, object_value, text_value


@dataclass(frozen=True)
class Question:
    question_id: str
    prompt: str
    options: tuple[str, ...]
    answer: str

    def contains_option(self, option):
        return option in self.options

    def payload(self):
        return {
            'question_id': self.question_id,
            'prompt': self.prompt,
            'options': list(self.options),
            'answer': self.answer,
        }


def validate_questions(raw_questions):
    questions = {}
    for raw_question in list_value(raw_questions, 'questions'):
        raw = object_value(raw_question, 'question')
        question_id = text_value(raw.get('question_id'), 'question_id')
        if question_id in questions:
            raise ApiError(400, 'duplicate_question', f'duplicate question {question_id}')
        question = Question(
            question_id,
            text_value(raw.get('prompt'), 'prompt'),
            distinct_text(raw.get('options'), f'{question_id} options'),
            text_value(raw.get('answer'), 'answer'),
        )
        if not question.contains_option(question.answer):
            raise ApiError(400, 'invalid_answer_key', f'{question_id} answer is outside its options')
        questions[question_id] = question
    if not questions:
        raise ApiError(400, 'empty_lesson', 'a lesson requires at least one question')
    return tuple(questions.values())
