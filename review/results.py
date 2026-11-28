from answers.eligibility import HINTED, INDEPENDENT


def group_question_results(lesson, roster, receipts):
    by_question = {question.question_id: {INDEPENDENT: [], HINTED: []} for question in lesson.questions}
    for receipt in sorted(receipts, key=lambda receipt: roster.position(receipt.seat_id)):
        by_question[receipt.question_id][receipt.category].append(receipt.payload())
    return [
        {'question_id': question.question_id, 'prompt': question.prompt,
         'groups': by_question[question.question_id]}
        for question in lesson.questions
    ]
