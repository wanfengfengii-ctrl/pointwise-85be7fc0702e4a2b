from tests.support import HttpCase


class HttpTests(HttpCase):
    def test_request_and_resource_errors_do_not_bind_operations(self):
        round_id = self.opened()['round_id']
        self.assertEqual('unknown_route', self.call('/unknown', 404)['error'])
        self.assertEqual('invalid_request', self.call('/close', 400, round_id=True)['error'])
        self.assertEqual('unknown_round', self.call('/screen', 404, round_id=round_id + 100)['error'])
        self.assertEqual('unknown_card', self.show(round_id, 'missing', 'persistent', status=404)['error'])
        self.assertEqual(1, self.show(round_id, 'K1', 'persistent')['event']['sequence'])
        missing = self.call('/submit', 400, round_id=round_id, seat_id='S1', question_id='Q1', operation_id='answer')
        self.assertEqual('invalid_request', missing['error'])
        self.assertEqual('unknown_question', self.answer(round_id, 'absent', 'S1', 'A', 'answer', status=404)['error'])
        self.assert_grade(self.answer(round_id, 'Q1', 'S1', 'A', 'answer'), 'independent', 1)

    def test_answer_first_while_stale_delivery_can_arrive(self):
        round_id = self.opened()['round_id']
        self.show(round_id, 'K1', 'first')
        delivery = self.arm('/publish', phase='before', pause=True)
        showing = self.workers.submit(self.show, round_id, 'K2', 'second', status=202)
        self.assertTrue(delivery.reached.wait(timeout=4))
        cut = self.arm('/cut', phase='after', pause=True)
        answering = self.workers.submit(self.answer, round_id, 'Q1', 'S2', 'A', 'early')
        self.assertTrue(cut.reached.wait(timeout=4))
        try:
            self.assert_pending(self.call('/lookup', 202, round_id=round_id, operation_id='early'))
            stable = self.answer(round_id, 'Q2', 'S1', 'D', 'unaffected')
            self.assert_grade(stable, 'independent', 1)
            delivery.release.set()
            self.assert_pending(showing.result(timeout=4))
            self.assertEqual([1], [event['sequence'] for event in self.call('/screen', round_id=round_id)['events']])
        finally:
            delivery.release.set()
            cut.release.set()
        early = answering.result(timeout=5)
        self.assert_grade(early, 'independent', 1)
        late = self.show(round_id, 'K2', 'second')
        self.assertEqual(2, late['event']['sequence'])
        later_answer = self.answer(round_id, 'Q1', 'S1', 'A', 'later')
        self.assert_grade(later_answer, 'hinted', 1)
        self.assertEqual(early, self.answer(round_id, 'Q1', 'S2', 'A', 'early'))
        groups = self.close_and_read(round_id)['questions'][0]['groups']
        self.assertEqual({'independent': [early['receipt']], 'hinted': [later_answer['receipt']]}, groups)

    def test_lost_cut_response_can_be_retried_with_same_parameters(self):
        round_id = self.opened()['round_id']
        self.show(round_id, 'K1', 'first')
        self.arm('/publish', phase='before', drop=True)
        self.assert_pending(self.show(round_id, 'K2', 'second', status=202))
        self.arm('/cut', phase='after', drop=True)
        self.assert_pending(self.answer(round_id, 'Q1', 'S1', 'A', 'affected', status=202))
        self.assert_grade(self.answer(round_id, 'Q2', 'S1', 'D', 'stable'), 'independent', 1)
        self.reopen()
        self.show(round_id, 'K2', 'second')
        self.assert_grade(self.answer(round_id, 'Q1', 'S1', 'A', 'affected'), 'hinted', 1)
