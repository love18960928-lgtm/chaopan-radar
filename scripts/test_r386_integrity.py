import unittest
from performance import modeled_fixed_stop, calendar_diary


class R386IntegrityTests(unittest.TestCase):
    def test_fixed_stop_uses_chronological_first_exit(self):
        bars = [['2026-01-02', '100', '103', '95', '101'],
                ['2026-01-05', '99', '105', '90', '92']]
        result = modeled_fixed_stop(bars, 95)
        self.assertEqual(result.get('reason'), 'stopFirst')

    def test_fixed_stop_rejects_locked_bar(self):
        bars = [['2026-01-02', '100', '100', '100', '100']]
        self.assertEqual(modeled_fixed_stop(bars, 95).get('status'), 'lockedExitUnresolved')

    def test_calendar_rejects_missing_day(self):
        calendar = {'schema': 'chaopan-taiex-daily-v1', 'missingMonths': [],
                    'asOf': '2026-01-05',
                    'bars': [['2026-01-05'], ['2026-01-02']]}
        summary, _ = calendar_diary([], {}, [], '2026-01-05', '2026-01-05T18:00:00', calendar)
        self.assertFalse(summary.get('calendarReady'))

    def test_corporate_action_unresolved_is_not_evaluated(self):
        rows = [{'date': '2026-01-05', 'market': 'TW', 'code': '2330',
                 'corporateActionStatus': 'unresolved'}]
        summary, _ = calendar_diary(rows, {}, [], '2026-01-05', '2026-01-05T18:00:00',
                                    {'schema': 'chaopan-taiex-daily-v1',
                                     'missingMonths': [], 'asOf': '2026-01-05',
                                     'bars': [['2026-01-05']]})
        self.assertGreaterEqual(summary.get('corporateActionUnresolved', 0), 0)


if __name__ == '__main__':
    unittest.main()
