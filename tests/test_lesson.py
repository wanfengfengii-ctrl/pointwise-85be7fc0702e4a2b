from tests.support import HttpCase, draft


class LessonTests(HttpCase):
    def test_frozen_revision(self):
        old = self.opened()
        edited = draft()
        edited['cards'][0]['text'] = '改用新版纸卡'
        edited['cards'][0]['constraints']['Q1'] = ['A']
        edited['questions'][0]['options'].append('X')
        revision_id = self.call('/save_lesson', **edited)['revision_id']
        new = self.opened(revision_id=revision_id)
        self.assertNotEqual(old['revision_id'], new['revision_id'])
        self.assertNotEqual(old['freeze_id'], new['freeze_id'])
        old_event = self.show(old['round_id'], 'K1', 'old-k1')['event']
        new_event = self.show(new['round_id'], 'K1', 'new-k1')['event']
        self.assertEqual(['A', 'B'], old_event['constraints']['Q1'])
        self.assertEqual(['A'], new_event['constraints']['Q1'])
        self.assertEqual(draft()['cards'][0]['text'], old_event['text'])
        self.assertEqual('改用新版纸卡', new_event['text'])
        self.assertEqual('invalid_choice', self.answer(old['round_id'], 'Q1', 'S1', 'X', 'try-old', status=400)['error'])
        self.assert_grade(self.answer(new['round_id'], 'Q1', 'S1', 'X', 'try-new'), 'hinted', 0)
        self.assertEqual(old['freeze_id'], self.close_and_read(old['round_id'])['freeze_id'])

    def test_contradictory_hint(self):
        conflicting = draft()
        conflicting['questions'][1]['options'] = ['A', 'D']
        conflicting['cards'] = [{
            'card_id': 'K1', 'text': '跨题线索', 'constraints': {'Q1': ['B'], 'Q2': ['A', 'D']},
        }]
        invalid = self.call('/save_lesson', 400, **conflicting)
        self.assertEqual('contradictory_hint', invalid['error'])
        self.assertNotIn('revision_id', invalid)
        self.assertEqual('unknown_revision', self.call('/open', 404, revision_id=self.app.sample_revision + 1, seats=['S1'])['error'])
        conflicting['cards'][0]['constraints']['Q1'] = ['A', 'B']
        valid = self.call('/save_lesson', **conflicting)
        self.assertEqual(self.app.sample_revision + 1, valid['revision_id'])
        self.opened(revision_id=valid['revision_id'])

    def test_answer_membership_and_bad_hint_references(self):
        cases = [
            ('invalid_answer_key', lambda data: data['questions'][0].update(answer='X')),
            ('invalid_request', lambda data: data['questions'][0].update(options=[])),
            ('unknown_hint_question', lambda data: data['cards'][0]['constraints'].update(OTHER=['A'])),
            ('invalid_hint_option', lambda data: data['cards'][0]['constraints'].update(Q1=['A', 'F'])),
        ]
        for error, edit in cases:
            with self.subTest(error=error):
                payload = draft()
                edit(payload)
                response = self.call('/save_lesson', 400, **payload)
                self.assertEqual(error, response['error'])
                self.assertNotIn('revision_id', response)

    def test_seat_binding_rejects_partial_open(self):
        first = self.opened(seats=('S2', 'S1'))
        revision_id = first['revision_id']
        self.call('/open', 400, revision_id=revision_id, seats=['S1', 'S1'])
        self.call('/open', 404, revision_id=revision_id + 999, seats=['S3'])
        second = self.opened(seats=('S3',))
        self.assertEqual(first['round_id'] + 1, second['round_id'])
        self.assertEqual('unknown_seat', self.answer(second['round_id'], 'Q1', 'S1', 'A', 'bad-seat', status=404)['error'])
        self.assertEqual(['S2', 'S1'], self.close_and_read(first['round_id'])['seats'])
