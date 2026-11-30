"""Round 14: reject malformed rows, not just malformed surviving rows."""
import unittest
from unittest.mock import patch
import update_taiex_daily as src
from test_r225_index_source_fallback import ROWS, MONTH, payload

class MonthIntegrity(unittest.TestCase):
    def check_bad(self, row, message):
        with self.assertRaisesRegex(ValueError, message):
            src.parse_month_ohlc([ROWS[0], row], MONTH)
    def test_short_row(self): self.check_bad(['115/11/27'], 'Incomplete')
    def test_missing_high(self): self.check_bad(['115/11/27',100,'--',99,101], 'Missing')
    def test_zero_price(self): self.check_bad(['115/11/27',100,102,0,101], 'Missing')
    def test_wrong_month_hidden_by_bad_price(self): self.check_bad(['115/10/30',100,'--',99,101], 'wrong-month')
    def test_identical_duplicate(self): self.check_bad(ROWS[0], 'Duplicate')
    def test_nonfinite(self): self.check_bad(['115/11/27',100,'NaN',99,101], 'Missing')
    def test_fallback_on_partial_rows(self):
        broken=[ROWS[0],['115/11/27']]
        with patch.object(src,'urlopen',side_effect=[payload(broken),payload(broken),payload(ROWS)]) as f, patch.object(src.time,'sleep'):
            self.assertEqual(src.monthly(MONTH,src.INDEX_PATHS[0]),ROWS)
            self.assertEqual(f.call_count,3)
    def test_official_fixture_unchanged(self):
        self.assertEqual(len(src.parse_month_ohlc(ROWS,MONTH)),20)
