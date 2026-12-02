import unittest

from ruralhandoff.answer_spans.continuation import adjudicate


def saved(*citations, context='落物交接'):
    return {'context_terms': list(context),
            'details': {'citations': [{'identifier': identifier, 'start': 0, 'end': len(quote), 'quote': quote}
                                      for identifier, quote in citations]}}


class TestContinuation(unittest.TestCase):
    def test_public_clues_keep_reference_connected(self):
        result = adjudicate(saved(('north', '落物交接须登记班线编号。'), ('west', '落物交接确认失主信息。')),
                            {'north', 'west'})
        self.assertEqual(result.status, 'public_clue_available')
        self.assertEqual(result.withheld, ())
        self.assertEqual(result.carried, ('落', '物', '交', '接'))

    def test_internal_wording_is_withheld_when_its_clause_is_revoked(self):
        result = adjudicate(saved(('north', '落物交接须登记班线编号。'),
                                  ('central', '落物交接封签编号只发给班线人员。'),
                                  context='落物交接封签'),
                            {'north'})
        self.assertEqual(result.status, 'public_clue_available')
        self.assertIn('封', result.withheld)
        self.assertIn('签', result.withheld)
        self.assertNotIn('封', result.carried)
        self.assertEqual(result.withheld_clues, ('central',))

    def test_leading_revoked_clause_stops_round_from_claiming_same_point(self):
        result = adjudicate(saved(('central', '落物交接内规要求交叉复核。'),
                                  ('west', '落物交接确认失主信息。')),
                            {'west'})
        self.assertEqual(result.status, 'point_withheld')
        self.assertEqual(result.reason, 'leading_clue_withheld')
        self.assertEqual(result.clues, ('west',))

    def test_no_authorized_clue_means_nothing_to_continue(self):
        result = adjudicate(saved(('central', '落物交接内规要求交叉复核。')), set())
        self.assertEqual(result.status, 'no_public_clue')
        self.assertEqual(result.reason, 'quoted_clue_withheld')
        self.assertEqual(result.carried, ())

    def test_receipt_without_sources_has_no_continuation(self):
        result = adjudicate({'context_terms': [], 'details': {}}, set())
        self.assertEqual(result.status, 'no_prior_clue')


if __name__ == '__main__':
    unittest.main()
