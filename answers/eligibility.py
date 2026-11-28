INDEPENDENT = 'independent'
HINTED = 'hinted'


def remaining_options(question, cards):
    remaining = set(question.options)
    for card in cards:
        allowed = card.options_for(question.question_id)
        if allowed is not None:
            remaining.intersection_update(allowed)
    return frozenset(remaining)


def classify_answer(question, cards):
    return HINTED if len(remaining_options(question, cards)) == 1 else INDEPENDENT


def possible_categories(question, shown_cards, unresolved_cards):
    shown_cards = tuple(shown_cards)
    # Every valid constraint retains the answer, so all partial deliveries have a
    # candidate set between the no-delivery and all-delivered sets.
    return frozenset((
        classify_answer(question, shown_cards),
        classify_answer(question, shown_cards + tuple(unresolved_cards)),
    ))
