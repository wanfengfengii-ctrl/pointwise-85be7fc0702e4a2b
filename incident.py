"""Replay the two classroom incidents with the original HTTP relay fixture."""
import unittest

from classroom.protocol import post_json
from tests.support import HttpCase


MARKER = 'CLUE_ANSWER_ORDER_MISMATCH'


class Incident(HttpCase):
    def sequences(self, round_id):
        screen = self.call('/screen', round_id=round_id)
        return [event['sequence'] for event in screen['events']]

    def wrong_order(self, detail):
        print(f'{MARKER} {detail}', flush=True)
        self.fail(detail)

    def test_display_first_with_lost_reply(self):
        round_id = self.opened()['round_id']
        self.show(round_id, 'K1', 'first')
        loss = self.arm('/publish', phase='after', drop=True)
        self.assert_pending(self.show(round_id, 'K2', 'second', status=202))
        self.assertTrue(loss.reached.is_set())
        self.assertEqual(2, loss.reply[1]['event']['sequence'])
        self.assertEqual([1, 2], self.sequences(round_id))
        self.reopen()
        answer = self.answer(round_id, 'Q1', 'S2', 'A', 'after-both')
        self.assert_grade(self.answer(round_id, 'Q2', 'S1', 'D', 'stable'), 'independent', 1)
        self.assertEqual(answer, self.call('/lookup', round_id=round_id, operation_id='after-both'))
        review = self.close_and_read(round_id)
        self.assertEqual([1, 2], [event['sequence'] for event in review['display_timeline']])
        self.assertEqual(loss.reply[1], self.show(round_id, 'K2', 'second'))
        groups = review['questions'][0]['groups']
        if answer['receipt']['category'] == 'independent' and groups['independent'] == [answer['receipt']]:
            self.assert_grade(answer, 'independent', 1)
            self.wrong_order('display-first: K1 and K2 are visible but Q1 was accepted as independent')
        self.assertEqual([self.assert_grade(answer, 'hinted', 1)], groups['hinted'])

    def test_queued_display_crosses_confirmation(self):
        round_id = self.opened()['round_id']
        self.show(round_id, 'K1', 'first')
        delivery = self.arm('/publish', phase='before', pause=True)
        showing = self.workers.submit(post_json, self.app.url, '/show', {
            'round_id': round_id, 'card_id': 'K2', 'operation_id': 'second',
        }, timeout=12)
        try:
            self.assertTrue(delivery.reached.wait(timeout=4))
            confirmation = self.arm('/cut', phase='after', pause=True)
            answering = self.workers.submit(self.answer, round_id, 'Q1', 'S2', 'A', 'early')
            try:
                self.assertTrue(confirmation.reached.wait(timeout=4))
                self.assertEqual(200, confirmation.reply[0])
                self.assertEqual([1], [item['sequence'] for item in confirmation.reply[1]['events']])
                self.assert_pending(self.call('/lookup', 202, round_id=round_id, operation_id='early'))
                stable = self.answer(round_id, 'Q2', 'S1', 'D', 'stable')
                self.assert_grade(stable, 'independent', 1)
                delivery.release.set()
                show_status, first_reply = showing.result(timeout=4)
                before_acceptance = self.sequences(round_id)
                self.assert_pending(self.call('/lookup', 202, round_id=round_id, operation_id='early'))
            finally:
                confirmation.release.set()
        finally:
            delivery.release.set()
        early = answering.result(timeout=5)
        self.assert_grade(early, 'independent', 1)
        replay = self.show(round_id, 'K2', 'second')
        self.assertEqual(2, replay['event']['sequence'])
        self.assertEqual(early, self.answer(round_id, 'Q1', 'S2', 'A', 'early'))
        later = self.answer(round_id, 'Q1', 'S1', 'A', 'later')
        self.assert_grade(later, 'hinted', 1)
        review = self.close_and_read(round_id)
        self.assertEqual([1, 2], [event['sequence'] for event in review['display_timeline']])
        self.assertEqual({'independent': [early['receipt']], 'hinted': [later['receipt']]},
                         review['questions'][0]['groups'])
        if show_status == 200 and first_reply == replay and before_acceptance == [1, 2]:
            self.wrong_order('answer-first: queued K2 became visible while the Q1 receipt was still pending')
        self.assertEqual(202, show_status)
        self.assert_pending(first_reply)
        self.assertEqual([1], before_acceptance)


if __name__ == '__main__':
    unittest.main(verbosity=2)
