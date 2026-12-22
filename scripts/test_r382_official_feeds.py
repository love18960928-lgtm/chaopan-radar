"""Offline checks for TAIFEX session handling and TPEx turnover units."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import market_intel_v311 as market
import update_otc_r322 as otc

DAY = '2026-12-21'
MONTH = DAY[:7]
QUOTE = ['TX','202701',39575,39965,39056,39873,'▲1144','▲2.95%',53505,39892]
HEAD = ['契約','到期月份(週別)','開盤價','最高價','最低價','最後成交價','漲跌價',
        '漲跌%','*一般交易時段成交量','結算價']


def cells(values, span=1):
    return ''.join(f'<td colspan="{span}"><span>{v}</span></td>' for v in values)


def tx_report(*quotes):
    rows = ''.join('<tr>'+cells(r)+'</tr>' for r in (quotes or [QUOTE]))
    return ('日期：2026/12/21 2026/12/21 08:45~13:45 一般交易時段行情表'
            '<table><tr>'+cells(HEAD)+'</tr>'+rows+'</table>')


def oi_report():
    return ('三大法人-區分各期貨契約 日期：2026/12/21<table><tr>'+cells([''],3)
            +cells(['交易口數與契約金額','未平倉餘額'],6)+'</tr><tr>'
            +cells(['多方','空方','多空淨額']*2,2)+'</tr><tr>'
            +cells(['序號','商品名稱','身份別']+['口數','契約金額']*6)+'</tr>'
            '<tr><td rowspan="3">1</td><td rowspan="3">臺股期貨</td>'
            +cells(['自營商']+[0]*12)+'</tr><tr>'+cells(['投信']+[0]*12)+'</tr><tr>'
            +cells(['外資',51813,1,54432,2,-2619,-1,3546,3,111034,4,-107488,-1])
            +'</tr></table>')


def monthly(lots='701,579', close='304.80', day='115/12/21', unit='成交張數'):
    return {'stat':'ok','tables':[{'fields':['日期',unit,'金額（仟元）','筆數','櫃買指數','漲/跌'],
                                    'data':[[day,lots,'100,000','250',close,'4.64']]}]}


def bar(day=DAY, volume=None):
    return [day,302,306,301,304.8,volume]


class Futures(unittest.TestCase):
    def test_daily_last_not_settlement(self):
        row = market.taifex_tx_report(tx_report(),DAY)
        self.assertEqual((row['close'],row['change'],row['pct'],row['session']),(39873,1144,2.95,'日盤'))

    def test_roll_and_no_far_substitution(self):
        far = ['TX','202702',39665,40090,39192,39997,'▲1094','▲2.81%',208,40022]
        self.assertEqual(market.taifex_tx_report(tx_report(far,QUOTE),DAY)['contract'],'202701')
        bad = QUOTE.copy()
        bad[5] = '-'
        self.assertIsNone(market.taifex_tx_report(tx_report(bad,far),DAY))

    def test_stale_ambiguous_and_night(self):
        for text in (tx_report().replace('12/21','12/18',1),
                     tx_report().replace('一般交易時段行情表','盤後交易時段行情表'),
                     tx_report(QUOTE,QUOTE),tx_report().replace('最後成交價','結算價'),
                     tx_report().replace('08:45','15:00'),tx_report().replace('TX','MTX')):
            with self.subTest(text=text[:47]):
                self.assertIsNone(market.taifex_tx_report(text,DAY))

    def test_no_impossible_values(self):
        for index,value in [(3,30000),(4,46000),(7,'▲1.73%'),(8,0),(8,'-')]:
            row = QUOTE.copy()
            row[index] = value
            self.assertIsNone(market.taifex_tx_report(tx_report(row),DAY))

    def test_down_triangle_preserves_sign(self):
        quote = ['TX','202701',40100,40200,39300,39600,'▼-400','▼1.00%',10,39601]
        self.assertEqual(market.taifex_tx_report(tx_report(quote),DAY)['change'],-400)
        self.assertIsNone(market._signed_figure('▲-2'))
        self.assertIsNone(market._signed_figure('▼+1'))

    def test_primary_api_session_and_triangle(self):
        row = {'Date':DAY,'Contract':'TX','ContractMonth(Week)':'202701',
               'TradingSession':'一般','Last':'39873','Change':'▲1144'}
        self.assertEqual(market.taifex_tx([row],DAY)['pct'],2.95)
        self.assertIsNone(market.taifex_tx([dict(row,TradingSession='盤後')],DAY))
        self.assertIsNone(market.taifex_tx([row,row],DAY))
        self.assertIsNone(market.taifex_tx([dict(row,Last='-'),dict(row,**{'ContractMonth(Week)':'202702'})],DAY))

    def test_open_interest_not_trade_net(self):
        row = market.taifex_oi_report(oi_report(),DAY)
        self.assertEqual((row['longLots'],row['shortLots'],row['netLots']),(3546,111034,-107488))

    def test_reject_bad_net_wrong_unit_or_wrong_contract(self):
        for before,after in [('-107488','-2619'),('111034','111034.2'),('臺股期貨','小型臺指期貨'),
                             ('未平倉餘額','交易量'),('口數','金額'),('12/21','12/18'),
                             ('rowspan="3"','rowspan="2"'),('外資','自營商')]:
            self.assertIsNone(market.taifex_oi_report(oi_report().replace(before,after),DAY))

    def test_existing_primary_is_retained(self):
        out = {'asOf':DAY,'indices':{'taifex':{'date':DAY,'close':123}},
               'derivatives':{'foreignTxOI':{'date':DAY,'netLots':30}}}
        load = Mock()
        market.supplement_futures(out,load)
        load.assert_not_called()
        self.assertEqual(out['indices']['taifex']['close'],123)

    def test_one_feed_timeout_does_not_block_other(self):
        out = {'asOf':DAY,'sources':{'tx':{'status':'invalid'}}}
        with self.assertLogs(market.LOG,level='WARNING'):
            market.supplement_futures(out,Mock(side_effect=[TimeoutError(),oi_report()]))
        self.assertEqual(out['sources']['tx_fallback']['status'],'error')
        self.assertNotIn('indices',out)
        self.assertTrue(out['coverage']['taifex_foreign_tx'])

    def test_reject_yesterdays_fallback(self):
        out = {'asOf':'2026-12-22'}
        market.supplement_futures(out,Mock(side_effect=[tx_report(),oi_report()]))
        self.assertNotIn('indices',out)
        self.assertNotIn('derivatives',out)

    def test_fallback_provenance(self):
        out = {'asOf':DAY,'sources':{'tx':{'status':'invalid'}}}
        market.supplement_futures(out,Mock(side_effect=[tx_report(),oi_report()]))
        self.assertEqual(out['sources']['tx_primary']['status'],'invalid')
        self.assertEqual(out['sources']['tx']['status'],'ok')
        self.assertEqual(out['indices']['taifex']['close'],39873)


class Volume(unittest.TestCase):
    def test_roc_lots_to_shares(self):
        self.assertEqual(otc.parse_volume_month(monthly(),MONTH),{DAY:(304.8,701579000)})

    def test_already_shares_not_rescaled(self):
        doc = monthly('701579000',unit='成交股數',day=DAY)
        self.assertEqual(otc.parse_volume_month(doc,MONTH)[DAY][1],701579000)

    def test_no_money_or_unspecified_units(self):
        for unit in ['成交金額','筆數','成交量','金額（仟元）']:
            with self.assertRaises(ValueError):
                otc.parse_volume_month(monthly(unit=unit),MONTH)

    def test_malformed_volume_is_not_zero(self):
        for v in ('1,2','0','-','+10','1.2','NaN','1e5','-',None):
            with self.assertRaises(ValueError):
                otc.parse_volume_month(monthly(v),MONTH)

    def test_reject_wrong_month_or_duplicate(self):
        duplicate = monthly()
        duplicate['tables'][0]['data'] *= 2
        for doc in (duplicate,monthly(day='115/11/21'),monthly(day='115/12/32'),dict(monthly(),stat='error')):
            with self.assertRaises(ValueError):
                otc.parse_volume_month(doc,MONTH)

    def test_no_join_on_close_or_day_alone(self):
        for doc in (monthly(close='304.79'),monthly(day='115/12/18')):
            self.assertEqual(otc.add_volumes([bar()],lambda _:doc),[bar()])

    def test_no_mutation_replay_idempotent(self):
        old = [bar()]
        load = lambda _: monthly()
        updated = otc.add_volumes(old,load)
        self.assertEqual(updated,[bar(volume=701579000)])
        self.assertEqual(old,[bar()])
        self.assertEqual(otc.add_volumes(updated,load),updated)

    def test_history_budget_newest_first(self):
        load = Mock(side_effect=TimeoutError)
        old = [bar('2026-10-01'),bar('2026-11-02'),bar(volume=3000)]
        self.assertEqual(otc.add_volumes(old,load,budget=2),old)
        self.assertEqual([c.args[0] for c in load.call_args_list],['2026-12','2026-11'])

    def test_close_revision_invalidates_old_volume(self):
        with tempfile.TemporaryDirectory() as temp:
            prior = bar(volume=19000)
            prior[4] = 304.81
            updated = otc.update_volumes([bar(volume=19000)],[prior],Path(temp)/'empty',Mock(side_effect=TimeoutError))
            self.assertEqual(updated,[bar()])

    def test_history_is_optional_and_never_overrides_online_correction(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'seed.csv'
            self.assertEqual(otc.seed_verified_volumes([bar()],path),[bar()])
            path.write_text('date,tpex_close,traded_lots\n'+DAY+',304.8,10\n',encoding='utf8')
            self.assertEqual(otc.seed_verified_volumes([bar()],path),[bar(volume=10000)])
            self.assertEqual(otc.seed_verified_volumes([bar(volume=4000)],path),[bar(volume=4000)])
            self.assertEqual(otc.update_volumes([bar()],[],path,lambda _:monthly()),[bar(volume=701579000)])
            path.write_text('date,tpex_close,traded_lots\n'+DAY+',304.81,10\n',encoding='utf8')
            self.assertEqual(otc.seed_verified_volumes([bar()],path),[bar()])
            path.write_text('date,tpex_close,traded_lots\n'+DAY+',304.8,10\n'+DAY+',304.8,20\n',encoding='utf8')
            self.assertEqual(otc.seed_verified_volumes([bar()],path),[bar()])


if __name__=='__main__':
    unittest.main()

