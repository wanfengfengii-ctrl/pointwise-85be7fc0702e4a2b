from tests.support import HttpCase, draft


class StartupTests(HttpCase):
    def test_repeat_initialization_keeps_revisions_receipts_and_review(self):
        sample_id = self.app.sample_revision
        edited = draft()
        edited['cards'][0]['text'] = '教师新增修订，查阅纸本边签。'
        revision_id = self.call('/save_lesson', **edited)['revision_id']
        opened = self.opened(revision_id=revision_id)
        round_id = opened['round_id']
        shown = self.show(round_id, 'K1', 'shown')
        answer = self.answer(round_id, 'Q1', 'S1', 'A', 'answered')
        review = self.close_and_read(round_id)
        for _ in range(2):
            self.reopen()
            self.assertEqual(sample_id, self.app.sample_revision)
            self.assertEqual(answer, self.call('/lookup', round_id=round_id, operation_id='answered'))
            self.assertEqual(review, self.close_and_read(round_id))
            self.assertEqual(shown, self.show(round_id, 'K1', 'shown'))
            self.assertEqual(review['display_timeline'], self.call('/screen', round_id=round_id)['events'])
        later = self.opened(revision_id=revision_id)
        self.assertEqual(opened['freeze_id'], later['freeze_id'])
        actual = self.show(later['round_id'], 'K1', 'edition-show')['event']
        self.assertEqual(edited['cards'][0]['text'], actual['text'])
        next_revision_id = self.call('/save_lesson', **draft())['revision_id']
        self.assertEqual(revision_id + 1, next_revision_id)
