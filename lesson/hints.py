from dataclasses import dataclass

from classroom.protocol import ApiError, distinct_text, list_value, object_value, text_value


@dataclass(frozen=True)
class HintCard:
    card_id: str
    text: str
    constraints: tuple[tuple[str, tuple[str, ...]], ...]

    def options_for(self, question_id):
        for target_id, options in self.constraints:
            if target_id == question_id:
                return options
        return None

    def payload(self):
        return {
            'card_id': self.card_id,
            'text': self.text,
            'constraints': {question_id: list(options) for question_id, options in self.constraints},
        }

    @classmethod
    def from_payload(cls, value):
        raw = object_value(value, 'card')
        constraints = object_value(raw.get('constraints'), 'constraints')
        return cls(
            text_value(raw.get('card_id'), 'card_id'),
            text_value(raw.get('text'), 'card text'),
            tuple((text_value(question_id, 'constraint question_id'),
                   distinct_text(options, f'{question_id} constraint'))
                  for question_id, options in sorted(constraints.items())),
        )


def validate_hint_cards(raw_cards, questions):
    by_question = {question.question_id: question for question in questions}
    cards = {}
    for raw in list_value(raw_cards, 'cards'):
        card = HintCard.from_payload(raw)
        if card.card_id in cards:
            raise ApiError(400, 'duplicate_card', f'duplicate card {card.card_id}')
        for question_id, options in card.constraints:
            question = by_question.get(question_id)
            if question is None:
                raise ApiError(400, 'unknown_hint_question', f'{card.card_id} refers to {question_id}')
            if any(not question.contains_option(option) for option in options):
                raise ApiError(400, 'invalid_hint_option', f'{card.card_id} has foreign options for {question_id}')
            if question.answer not in options:
                raise ApiError(400, 'contradictory_hint', f'{card.card_id} excludes the answer to {question_id}')
        cards[card.card_id] = card
    return tuple(cards.values())
