from tests.support import HttpCase


class ReviewTests(HttpCase):
    def test_close_after_pending_answer(self):
        round_id = self.opened()['round_id']
        early = self.answer(round_id, 'Q1', 'S1', 'A', 'early')
        self.show(round_id, 'K1', 'first')
        publish = self.arm('/publish', phase='before', pause=True)
        showing = self.workers.submit(self.show, round_id, 'K2', 'second')
        self.assertTrue(publish.reached.wait(timeout=4))
        try:
            self.assertEqual('pending_display', self.call('/close', 202, round_id=round_id)['reason'])
            self.arm('/cut', phase='before', drop=True)
            pending = self.answer(round_id, 'Q1', 'S2', 'A', 'waiting', status=202)
            self.assert_pending(pending)
            self.assertEqual(pending, self.call('/lookup', 202, round_id=round_id, operation_id='waiting'))
            self.assertEqual('operation_conflict', self.answer(round_id, 'Q1', 'S2', 'B', 'waiting', status=409)['error'])
            q2 = self.answer(round_id, 'Q2', 'S1', 'E', 'stable')
            self.assert_grade(q2, 'independent', 0)
            deferred = self.call('/close', 202, round_id=round_id)
            self.assert_pending(deferred)
            self.assertEqual('pending_answers', deferred['reason'])
            self.assertNotIn('review_id', deferred)
            self.assertEqual('unknown_review', self.call('/get_review', 404, review_id=f'review-{round_id}')['error'])
        finally:
            publish.release.set()
        displayed = showing.result(timeout=5)
        self.assertEqual(2, displayed['event']['sequence'])
        self.assertEqual('pending_answers', self.call('/close', 202, round_id=round_id)['reason'])
        self.reopen()
        self.assertEqual(pending, self.call('/lookup', 202, round_id=round_id, operation_id='waiting'))
        later = self.answer(round_id, 'Q1', 'S2', 'A', 'waiting')
        self.assert_grade(later, 'hinted', 1)
        review = self.close_and_read(round_id)
        self.assertEqual([1, 2], [item['sequence'] for item in review['display_timeline']])
        self.assertEqual({'independent': [early['receipt']], 'hinted': [later['receipt']]},
                         review['questions'][0]['groups'])
        self.assertEqual([q2['receipt']], review['questions'][1]['groups']['independent'])
        self.assertEqual(review, self.close_and_read(round_id))
        self.assertEqual('round_closed', self.show(round_id, 'K1', 'new-show', status=409)['error'])
        self.assertEqual('round_closed', self.answer(round_id, 'Q2', 'S2', 'D', 'new-answer', status=409)['error'])
        self.assertEqual(displayed, self.show(round_id, 'K2', 'second'))

    def test_close_recovers_screen_fact_without_a_show_retry(self):
        round_id = self.opened()['round_id']
        self.arm('/publish', phase='after', drop=True)
        self.assert_pending(self.show(round_id, 'K1', 'first', status=202))
        current = self.call('/screen', round_id=round_id)['current']
        review = self.close_and_read(round_id)
        self.assertEqual([current], review['display_timeline'])
        self.assertEqual(current, self.show(round_id, 'K1', 'first')['event'])

    def test_review_sorts_within_a_category_by_roster(self):
        round_id = self.opened(seats=('S2', 'S1'))['round_id']
        first = self.answer(round_id, 'Q1', 'S1', 'B', 's1')
        second = self.answer(round_id, 'Q1', 'S2', 'A', 's2')
        review = self.close_and_read(round_id)
        self.assertEqual([second['receipt'], first['receipt']], review['questions'][0]['groups']['independent'])
