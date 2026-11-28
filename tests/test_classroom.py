from classroom.protocol import canonical_json
from tests.support import HttpCase, draft


class ClassroomTests(HttpCase):
    def test_answer_without_hint(self):
        round_id = self.opened()['round_id']
        self.assertEqual({'round_id': round_id, 'events': [], 'current': None}, self.call('/screen', round_id=round_id))
        wrong = self.answer(round_id, 'Q1', 'S1', 'B', 'wrong')
        right = self.answer(round_id, 'Q1', 'S2', 'A', 'right')
        self.assert_grade(wrong, 'independent', 0)
        self.assert_grade(right, 'independent', 1)
        self.assertEqual(wrong, self.call('/lookup', round_id=round_id, operation_id='wrong'))
        groups = self.close_and_read(round_id)['questions'][0]['groups']
        self.assertEqual([0, 1], [item['score'] for item in groups['independent']])
        self.assertEqual([], groups['hinted'])

    def test_two_hints_resolve_one_question(self):
        round_id = self.opened()['round_id']
        first = self.show(round_id, 'K1', 'first')['event']
        second = self.show(round_id, 'K2', 'second')['event']
        self.assertEqual([1, 2], [first['sequence'], second['sequence']])
        self.assertEqual({'Q1': ['A', 'B'], 'Q2': ['D', 'E']}, first['constraints'])
        self.assertEqual({'Q1': ['A', 'C'], 'Q2': ['D', 'E']}, second['constraints'])
        q1 = self.assert_grade(self.answer(round_id, 'Q1', 'S1', 'A', 'q1'), 'hinted', 1)
        q2 = self.assert_grade(self.answer(round_id, 'Q2', 'S1', 'E', 'q2'), 'independent', 0)
        review = self.close_and_read(round_id)
        self.assertEqual([first, second], review['display_timeline'])
        groups = {item['question_id']: item['groups'] for item in review['questions']}
        self.assertEqual([q1], groups['Q1']['hinted'])
        self.assertEqual([q2], groups['Q2']['independent'])
        actual = {item['question_id']: [item['category'], item['score']] for item in (q1, q2)}
        downstream = {key: {name: [item['score'] for item in group] for name, group in value.items()}
                      for key, value in groups.items()}
        print('POINTWISE_SCENARIO ' + canonical_json({
            'case_id': 'v4',
            'input': {'options': {'Q1': ['A', 'B', 'C'], 'Q2': ['D', 'E', 'F']},
                      'events': [first, second], 'choices': {'Q1': 'A', 'Q2': 'E'}},
            'expected': {'Q1': ['hinted', 1], 'Q2': ['independent', 0]},
            'actual': actual,
            'downstream_expected': {'Q1': {'hinted': [1], 'independent': []},
                                    'Q2': {'hinted': [], 'independent': [0]}},
            'downstream_actual': downstream,
            'code_paths': ['display/screen.py', 'answers/eligibility.py', 'answers/admission.py', 'review/results.py'],
            'oracle': 'AB and AC share only A, while DE and DE share both D and E. The key is A and D.',
        }))

    def test_lost_show_response(self):
        original_round = self.opened()
        round_id = original_round['round_id']
        self.show(round_id, 'K1', 'first')
        lost = self.arm('/publish', phase='after', drop=True)
        self.assert_pending(self.show(round_id, 'K2', 'second', status=202))
        self.assertTrue(lost.reached.is_set())
        self.assertEqual(2, lost.reply[1]['event']['sequence'])
        self.assertEqual(2, self.call('/screen', round_id=round_id)['current']['sequence'])
        self.reopen()
        cut = self.arm('/cut', phase='after', pause=True)
        affected = self.workers.submit(self.answer, round_id, 'Q1', 'S2', 'A', 'affected')
        self.assertTrue(cut.reached.wait(timeout=4))
        try:
            self.assert_pending(self.call('/lookup', 202, round_id=round_id, operation_id='affected'))
            self.assert_grade(self.answer(round_id, 'Q2', 'S1', 'D', 'stable'), 'independent', 1)
        finally:
            cut.release.set()
        result = affected.result(timeout=5)
        self.assert_grade(result, 'hinted', 1)
        replay = self.show(round_id, 'K2', 'second')
        self.assertEqual(lost.reply[1], replay)
        conflict = self.show(round_id, 'K1', 'second', status=409)
        self.assertEqual('operation_conflict', conflict['error'])
        review = self.close_and_read(round_id)
        self.assertEqual([1, 2], [event['sequence'] for event in review['display_timeline']])
        self.assertEqual([result['receipt']], review['questions'][0]['groups']['hinted'])

    def test_original_submission_after_reopen(self):
        round_id = self.opened()['round_id']
        original = self.answer(round_id, 'Q1', 'S1', 'A', 'early')
        self.assert_grade(original, 'independent', 1)
        self.show(round_id, 'K1', 'first')
        self.show(round_id, 'K2', 'second')
        self.reopen()
        self.assertEqual(original, self.answer(round_id, 'Q1', 'S1', 'A', 'early'))
        self.assertEqual(original, self.call('/lookup', round_id=round_id, operation_id='early'))
        review = self.close_and_read(round_id)
        self.assertEqual([original['receipt']], review['questions'][0]['groups']['independent'])
        self.assertEqual(original, self.answer(round_id, 'Q1', 'S1', 'A', 'early'))

    def test_changed_answer_conflicts(self):
        round_id = self.opened()['round_id']
        original = self.answer(round_id, 'Q1', 'S1', 'A', 'early')
        changed = self.answer(round_id, 'Q1', 'S1', 'B', 'early', status=409)
        duplicate = self.answer(round_id, 'Q1', 'S1', 'A', 'different', status=409)
        self.assertEqual('operation_conflict', changed['error'])
        self.assertEqual('duplicate_answer', duplicate['error'])
        another = self.opened()['round_id']
        self.assertEqual('operation_conflict', self.call('/lookup', 409, round_id=another, operation_id='early')['error'])
        self.assertEqual('unknown_operation', self.call('/lookup', 404, round_id=round_id, operation_id='different')['error'])
        self.assertEqual(original, self.call('/lookup', round_id=round_id, operation_id='early'))
        self.assertEqual([original['receipt']], self.close_and_read(round_id)['questions'][0]['groups']['independent'])

    def test_original_options_and_single_option_question(self):
        round_id = self.opened()['round_id']
        self.show(round_id, 'K1', 'first')
        self.show(round_id, 'K2', 'second')
        self.assert_grade(self.answer(round_id, 'Q1', 'S1', 'C', 'eliminated'), 'hinted', 0)
        self.assertEqual('invalid_choice', self.answer(round_id, 'Q1', 'S2', 'D', 'foreign', status=400)['error'])
        payload = draft()
        payload['questions'] = [{'question_id': 'Q1', 'prompt': '固定选项', 'options': ['A'], 'answer': 'A'}]
        payload['cards'] = []
        revision_id = self.call('/save_lesson', **payload)['revision_id']
        single = self.opened(revision_id=revision_id)['round_id']
        self.assert_grade(self.answer(single, 'Q1', 'S1', 'A', 'single'), 'hinted', 1)
