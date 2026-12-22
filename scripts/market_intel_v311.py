"""Official EOD ancillary feed with strict as-of and missing-data semantics.

Do not guess the meaning of brokerage branches, infer short positions, or mix
an index's latest date with a different date's institutional-flow data.
This optional task cannot break the existing price-volume collector.
"""
import argparse
import os
import csv
import io
import datetime as dt
import json
import logging
from html.parser import HTMLParser
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'data' / 'market-intel.json'
SCHEMA = 'chaopan.market.v311'
# Ordinary stock codes and published ETF-style codes; never include warrant codes.
SECURITY_CODE = r'(?:\d{4}|00\d{3}[A-Z]|00\d{4})'

def number(value):
    if isinstance(value, bool) or value is None: return None
    try:
        x = float(str(value).replace(',', '').replace('＋', '+').replace('−', '-').replace('－', '-').strip())
        return x if -1e16 < x < 1e16 else None
    except (ValueError, TypeError): return None

def date_iso(value):
    """Recognise ISO/Gregorian/ROC dates without confusing 2026/10/16 and ROC 115/10/16."""
    s = str(value or '').strip()
    m = re.fullmatch(r'(\d{3,4})[-/\.](\d{1,2})[-/\.](\d{1,2})', s)
    if m:
        y, mo, d = map(int,m.groups())
        if y < 1911: y += 1911
    else:
        m = re.fullmatch(r'(\d{2,3})年(\d{1,2})月(\d{1,2})日?',s)
        if m:
            y,mo,d = map(int,m.groups());y+=1911
        else:
            m=re.fullmatch(r'(\d{7,8})',s)
            if not m:return None
            q=m.group(1); y=int(q[:-4]);mo=int(q[-4:-2]);d=int(q[-2:]);
            if y<1911:y+=1911
    try: return dt.date(y,mo,d).isoformat()
    except ValueError: return None


def report_date(value):
    """Extract a provider's full date from its title, never infer from a URL.

    Example: '115年10月20日 三大法人...' is a dated report, but
    '10月20日' without a year is not certifiable.
    """
    direct = date_iso(value)
    if direct: return direct
    if value is None: return None
    s = str(value).replace(' ', '')
    # Require boundaries so a six-digit number is not mistaken for a year.
    match = re.search(r'(?<!\d)(\d{2,4})[年/.-](\d{1,2})[月/.-](\d{1,2})日?(?!\d)', s)
    if match:
        return date_iso('/'.join(match.groups()))
    match = re.search(r'(?<!\d)(\d{7,8})(?!\d)', s)
    return date_iso(match.group(1)) if match else None

def twse_t86(payload, target):
    """Parse the named-column TWSE T86; figures are in shares, not lots."""
    if not isinstance(payload,dict) or payload.get('stat') not in (None,'OK'):return {}
    dated=report_date(payload.get('date')) or report_date(payload.get('title'))
    if dated != target: return {}
    columns=payload.get('fields') or []
    rows=payload.get('data') or []
    fields = [re.sub(r'\s+', '', str(x)).replace('（','(').replace('）',')') for x in columns]
    # Exact column names are critical: 外資自營商買賣超股數 and
    # 自營商買賣超股數 are distinct. A substring match silently returns
    # the former (often zero), corrupting the listed dealer total.
    def exact(*candidates):
        return next((i for candidate in candidates for i, field in enumerate(fields)
                     if field == candidate), None)
    col=exact('證券代號','股票代號')
    name_col=exact('證券名稱','股票名稱')
    fr=exact('外陸資買賣超股數(不含外資自營商)', '外陸資買賣超股數')
    tr=exact('投信買賣超股數')
    dl=exact('自營商買賣超股數')
    if None in (col,fr,tr,dl):return {}
    result={}
    for row in rows:
        if not isinstance(row,list) or len(row)<=max(col,fr,tr,dl):continue
        code=str(row[col]).strip()
        if not re.fullmatch(SECURITY_CODE,code):continue
        vals=[number(row[i]) for i in (fr,tr,dl)]
        if any(v is None for v in vals):continue
        result['上市-'+code]={'date':target,'foreignLots':round(vals[0]/1000,3),'trustLots':round(vals[1]/1000,3),'dealerLots':round(vals[2]/1000,3),'source':'TWSE T86','broker':None,
            'name':str(row[name_col]).strip() if name_col is not None and len(row)>name_col else ''}
    return result

def tpex_3insti(payload, target):
    """Accept only explicitly recognised, day-stamped official TPEx fields."""
    # Several TPEx OpenAPI versions expose a list, some wrap it as data[].
    envelope_date = report_date(payload.get('date') or payload.get('Date')) if isinstance(payload,dict) else None
    if isinstance(payload,dict):payload=payload.get('data') or payload.get('items') or payload.get('records')
    if not isinstance(payload,list):return {}
    result={}
    keys={'code':('證券代號','股票代號','代號','SecuritiesCompanyCode','SecuritiesCode'),
          'foreign':('外資及陸資買賣超股數','外資及陸資買賣超','Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-Difference'),
          'trust':('投信買賣超股數','投信買賣超','SecuritiesInvestmentTrustCompanies-Difference'),
          'dealer':('自營商買賣超股數合計','自營商買賣超股數','自營商買賣超','Dealers-Difference'),
          'date':('資料日期','日期','Date','TradeDate'),
          'name':('名稱','證券名稱','CompanyName','Name')}
    def pick(row, names):
        for name in names:
            if name in row:return row[name]
        return None
    for row in payload:
        if not isinstance(row,dict) or (report_date(pick(row,keys['date'])) or envelope_date)!=target:continue
        code=str(pick(row,keys['code']) or '').strip()
        if not re.fullmatch(SECURITY_CODE,code):continue
        vals=[number(pick(row,keys[k])) for k in ('foreign','trust','dealer')]
        if any(v is None for v in vals):continue
        result['上櫃-'+code]={'date':target,'foreignLots':round(vals[0]/1000,3),'trustLots':round(vals[1]/1000,3),'dealerLots':round(vals[2]/1000,3),'source':'TPEx 3insti','broker':None,
            'name':str(pick(row,keys['name']) or '').strip()}
    return result

def twse_fmtqik(payload,target):
    if not isinstance(payload,dict) or payload.get('stat') not in (None,'OK'):return None
    fields=payload.get('fields') or []
    for row in payload.get('data') or []:
        if not isinstance(row,list) or len(row)!=len(fields):continue
        d=date_iso(row[0]);label=str(fields[0])
        if d!=target or ('日期' not in label and 'date' not in label.lower()):continue
        j=next((i for i,k in enumerate(fields) if '發行量加權股價指數' in str(k) or '加權股價指數' in str(k)),None)
        k=next((i for i,k in enumerate(fields) if '漲跌點數' in str(k) or '漲跌點' in str(k)),None)
        if j is None or k is None:continue
        close=number(row[j]);change=number(row[k]);
        if close is None or change is None or close-change<=0:continue
        return {'date':target,'close':close,'change':change,'pct':round(change/(close-change)*100,2),'source':'TWSE FMTQIK'}
    return None


def twse_bfi(payload,target):
    """Official cash net-buy totals: per row NTD, convert to NTD 100m (億元)."""
    if not isinstance(payload,dict) or payload.get('stat') not in (None,'OK') or (report_date(payload.get('date')) or report_date(payload.get('title')))!=target:
        return None
    fields=payload.get('fields') or []
    name_idx=next((j for j,f in enumerate(fields) if '單位名稱' in str(f)),None)
    net_idx=next((j for j,f in enumerate(fields) if '買賣差額' in str(f)),None)
    if None in (name_idx,net_idx):return None
    v={'foreign':None,'trust':None,'dealerSelf':None,'dealerHedge':None}
    for row in payload.get('data') or []:
        if not isinstance(row,list) or len(row)<=max(name_idx,net_idx):continue
        label=str(row[name_idx]);amount=number(row[net_idx]);
        if amount is None:continue
        if label.startswith('外資及陸資'):v['foreign']=amount
        elif label.strip()=='投信':v['trust']=amount
        elif '自營商' in label and '自行' in label:v['dealerSelf']=amount
        elif '自營商' in label and '避險' in label:v['dealerHedge']=amount
    if any(x is None for x in v.values()):return None
    return {'date':target,'unit':'億元','foreign':round(v['foreign']/1e8,3),
            'trust':round(v['trust']/1e8,3),'dealer':round((v['dealerSelf']+v['dealerHedge'])/1e8,3),
            'dealerSelf':round(v['dealerSelf']/1e8,3),'dealerHedge':round(v['dealerHedge']/1e8,3),'source':'TWSE BFI82U'}


# Optional TAIFEX reports for a verified session. Do not inherit a date from the request.
class _FuturesHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self.parts, self.stack = [], [], []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','noscript'):
            self.skip += 1
        if self.skip: return
        if tag=='table':
            self.stack.append([])
        elif self.stack and tag=='tr':
            self.stack[-1].append([])
        elif self.stack and self.stack[-1] and tag in ('td','th'):
            info=dict(attrs)
            self.stack[-1][-1].append(['', info.get('colspan','1'), info.get('rowspan','1')])

    def handle_data(self, data):
        if self.skip:return
        text=re.sub(r'\s+', '', data)
        if not text:return
        self.parts.append(text)
        if self.stack and self.stack[-1] and self.stack[-1][-1]:
            self.stack[-1][-1][-1][0]+=text

    def handle_endtag(self, tag):
        if tag in ('script','style','noscript'):
            self.skip=max(0,self.skip-1)
        if not self.skip and tag=='table' and self.stack:
            self.tables.append(self.stack.pop())


def _taifex_page(text, target):
    if not isinstance(text,str) or not 80<len(text)<=3000000 or date_iso(target)!=target:return None
    page=_FuturesHTML()
    page.feed(text)
    page.close()
    if page.stack:return None
    plain=''.join(page.parts)
    dates=re.findall(r'日期[：:]?(\d{4}/\d{1,2}/\d{1,2})',plain)
    if not dates or any(date_iso(d)!=target for d in dates):return None
    return plain,page.tables


def _signed_figure(value):
    """Read a signed value without changing a down triangle and minus sign into a plus."""
    s=value.strip().replace('−','-').replace('－','-').replace('＋','+')
    direction=s[:1] if s[:1] in ('▲','▼') else ''
    if direction:s=s[1:]
    if not re.fullmatch(r'[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',s):return None
    if (direction=='▲' and s.startswith('-')) or (direction=='▼' and s.startswith('+')):return None
    x=number(s)
    if x is None:return None
    return -abs(x) if direction=='▼' else x


def taifex_tx_report(text,target):
    doc=_taifex_page(text,target)
    if not doc:return None
    plain,tables=doc
    dates=re.findall(r'(\d{4}/\d{1,2}/\d{1,2})08:45[~～]13:45一般交易時段行情表',plain)
    if len(dates)!=1 or date_iso(dates[0])!=target or '盤後交易時段行情表' in plain:return None
    titles=['契約','到期月份(週別)','開盤價','最高價','最低價','最後成交價','漲跌價','漲跌%']
    matched=[t for t in tables if t and [c[0] for c in t[0][:8]]==titles]
    if len(matched)!=1:return None
    table=matched[0]
    fields=[c[0].lstrip('*') for c in table[0]]
    if fields.count('一般交易時段成交量')!=1 or fields.count('結算價')!=1:return None
    near={}
    for row in table[1:]:
        if len(row)<2 or row[0][0]!='TX':continue
        contract=row[1][0]
        if not re.fullmatch(r'\d{4}(?:0[1-9]|1[012])',contract):continue
        if contract<target[:7].replace('-',''):continue
        if contract in near or len(row)!=len(fields):return None
        near[contract]=[x[0] for x in row]
    if not near:return None
    month=min(near)
    values=near[month]
    o,h,l,c,chg=map(_signed_figure,values[2:7])
    pct=_signed_figure(values[7].removesuffix('%'))
    lots=_signed_figure(values[fields.index('一般交易時段成交量')])
    if None in (o,h,l,c,chg,pct,lots) or not 0<l<=min(o,c)<=max(o,c)<=h:return None
    if lots<=0 or not lots.is_integer() or c-chg<=0 or not values[7].endswith('%'):return None
    if abs(chg*100/(c-chg)-pct)>.011:return None
    return {'date':target,'close':c,'change':chg,'pct':pct,'contract':month,'session':'日盤',
            'source':'TAIFEX futDailyMarketExcel TX'}


def taifex_oi_report(text,target):
    doc=_taifex_page(text,target)
    if not doc:return None
    plain,tables=doc
    if '三大法人-區分各期貨契約' not in plain:return None
    hdr=[['','交易口數與契約金額','未平倉餘額'],
         ['多方','空方','多空淨額']*2,
         ['序號','商品名稱','身份別']+['口數','契約金額']*6]
    matched=[t for t in tables if [[x[0] for x in row] for row in t[:3]]==hdr]
    if len(matched)!=1:return None
    t=matched[0]
    if [v[1] for v in t[0]]!=['3','6','6'] or any(v[1]!='2' for v in t[1]):return None
    starts=[i for i,row in enumerate(t) if len(row)>=2 and row[1][0] in ('臺股期貨','台股期貨','TX')]
    if len(starts)!=1:return None
    start=starts[0]
    group=t[start:start+3]
    if [len(row) for row in group]!=[15,13,13] or any(c[2]!='3' for c in group[0][:2]):return None
    rows=[[v[0] for v in row[-13:]] for row in group]
    if rows[0][0]!='自營商' or rows[1][0]!='投信' or rows[2][0] not in ('外資','外資及陸資','外資及陸資法人'):return None
    # Use only the three "口數" columns under 未平倉餘額, never the amount or traded lots.
    amounts=[_signed_figure(rows[2][k]) for k in (7,9,11)]
    if any(a is None or not a.is_integer() for a in amounts):return None
    long,short,net=map(int,amounts)
    if min(long,short)<0 or net!=long-short:return None
    return {'date':target,'contract':'臺股期貨 TX','trader':rows[2][0],
            'longLots':long,'shortLots':short,'netLots':net,'unit':'口',
            'source':'TAIFEX futContractsDateExcel'}


def _official_html(url):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'text/html'})
    with urllib.request.urlopen(req,timeout=12) as res:
        if res.status!=200 or urllib.parse.urlparse(res.geturl()).hostname!='www.taifex.com.tw':
            raise ValueError('unexpected TAIFEX response')
        raw=res.read(3000001)
    if len(raw)>3000000:raise ValueError('report too large')
    for charset in ('utf-8-sig','cp950'):
        try:return raw.decode(charset)
        except UnicodeDecodeError:pass
    raise ValueError('unrecognized TAIFEX encoding')


def supplement_futures(out, loader=_official_html):
    """Isolate the two official fallbacks so either may succeed independently."""
    target=out['asOf']
    for key,group,name,url,parser in [
        ('tx','indices','taifex','https://www.taifex.com.tw/cht/3/futDailyMarketExcel?commodity_id=TX',taifex_tx_report),
        ('taifex_foreign_tx','derivatives','foreignTxOI','https://www.taifex.com.tw/cht/3/futContractsDateExcel',taifex_oi_report),
    ]:
        prior=(out.get(group) or {}).get(name)
        if isinstance(prior,dict) and prior.get('date')==target:continue
        sources=out.setdefault('sources',{})
        try:
            row=parser(loader(url),target)
            if not row or row['date']!=target:
                sources[key+'_fallback']={'status':'invalid','detail':'報表日期、欄位或數值未通過核對'}
                continue
            sources[key+'_primary']=sources.get(key,{'status':'not_checked'})
            sources[key+'_fallback']={'status':'ok','detail':row['source']}
            sources[key]={'status':'ok','detail':row['source']}
            out.setdefault(group,{})[name]=row
            out.setdefault('coverage',{})[key]=True
        except Exception as ex:
            sources[key+'_fallback']={'status':'error','detail':type(ex).__name__}
            LOG.warning('TAIFEX fallback pending for %s: %s',key,type(ex).__name__)



def taifex_tx(payload,target):
    """Report only when fields positively identify daytime TX near-month close."""
    if not isinstance(payload,list):return None
    candidates=[]
    for row in payload:
        if not isinstance(row,dict):continue
        def get(*names):
            for n in names:
                if n in row:return str(row[n]).strip()
            return ''
        date=date_iso(get('交易日期','TradeDate','Date'))
        product=get('商品代號','商品','Product','ProductCode','Contract')
        session=get('交易時段','TradingSession','Session')
        contract=get('到期月份(週別)','到期月份','ContractMonth(Week)','ContractMonth')
        if date!=target or product not in ('TX','臺股期貨','台股期貨') or session not in ('一般','一般交易時段','日盤','Regular','0') or not re.match(r'^\d{6}$',contract):continue
        if not 1<=int(contract[4:])<=12 or contract<target[:7].replace('-',''):continue
        close=number(get('Last','收盤價','最後成交價','ClosingPrice','Close'))
        change=_signed_figure(get('漲跌價','漲跌','Change'))
        # Select the nearest dated contract before checking its quote.
        candidates.append((contract,close,change))
    if not candidates:return None
    near=min(x[0] for x in candidates)
    values=[x for x in candidates if x[0]==near]
    if len(values)!=1:return None
    contract,close,change=values[0]
    if close is None or close<=0 or change is None or close-change<=0:return None
    return {'date':target,'close':close,'change':change,'pct':round(change/(close-change)*100,2),
            'contract':contract,'session':'日盤','source':'TAIFEX DailyMarketReportFut'}

def twse_margin(payload,target):
    """TWSE MI_MARGN day-identified, 4-digit common shares only.

    Table has repeated column names under 融資 and 融券: take first and second
    exact pairs, with the published unit 張. Report current-day balance as
    preliminary until next-day institution corrections are incorporated.
    """
    if not isinstance(payload,dict) or payload.get('stat') not in (None,'OK') or (report_date(payload.get('date')) or report_date(payload.get('title')) or report_date(payload.get('creditTitle')))!=target:return {}
    tables=list(payload.get('tables') or [])
    # MI_MARGN has published both tables[] and creditFields/creditList layouts.
    if payload.get('creditFields') and payload.get('creditList'):
        tables.append({'fields':payload['creditFields'],'data':payload['creditList']})
    if payload.get('fields') and payload.get('data'):
        tables.append({'fields':payload['fields'],'data':payload['data']})
    for table in tables:
        if not isinstance(table,dict):continue
        fields=[str(x).strip() for x in table.get('fields') or []]
        balances=[i for i,f in enumerate(fields) if f=='今日餘額']
        priors=[i for i,f in enumerate(fields) if f=='前日餘額']
        if len(balances)!=2 or len(priors)!=2 or '代號' not in fields:continue
        ci=fields.index('代號');out={}
        for row in table.get('data') or []:
            if not isinstance(row,list) or len(row)<=max(ci,*balances,*priors):continue
            code=str(row[ci]).strip()
            if not re.fullmatch(SECURITY_CODE,code):continue
            vals=[number(row[i]) for i in [priors[0],balances[0],priors[1],balances[1]]]
            if any(v is None or v<0 for v in vals):continue
            out['上市-'+code]={
                'date':target,'marginPreviousLots':vals[0],'marginLots':vals[1],
                'shortPreviousLots':vals[2],'shortLots':vals[3],
                'marginDeltaLots':vals[1]-vals[0],'shortDeltaLots':vals[3]-vals[2],
                'provisional':True,'source':'TWSE MI_MARGN'}
        if out:return out
    return {}

def tpex_otc_index(payload,target):
    """TPEx indexSummary named table; reject if published date cannot match."""
    if not isinstance(payload,dict):return None
    dated=date_iso(payload.get('date') or payload.get('Date') or payload.get('reportDate'))
    if dated!=target:return None
    for table in payload.get('tables') or []:
        fields=[str(x) for x in table.get('fields') or []]
        if not all(any(key in f for f in fields) for key in ('指數','收市指數')):continue
        labeli=next((i for i,f in enumerate(fields) if f=='指數'),None)
        closei=next((i for i,f in enumerate(fields) if '收市指數' in f),None)
        changei=next((i for i,f in enumerate(fields) if f=='漲跌'),None)
        pcti=next((i for i,f in enumerate(fields) if '%' in f or '百分比' in f),None)
        if None in (labeli,closei,changei,pcti):continue
        for row in table.get('data') or []:
            if not isinstance(row,list) or len(row)!=len(fields) or str(row[labeli]).strip()!='櫃買指數':continue
            close,change,pct=[number(row[i]) for i in (closei,changei,pcti)]
            if any(x is None for x in (close,change,pct)) or close<=0:return None
            if abs(change/(close-change)*100-pct)>0.25:return None
            return {'date':target,'close':close,'change':change,'pct':pct,'source':'TPEx indexSummary'}
    return None

def fetch_json(url,timeout=18):
    req=urllib.request.Request(url,headers={'User-Agent':'ChaopanRadar/3.1.1 (GitHub Actions; public EOD data)','Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        if r.status!=200:raise IOError('HTTP status '+str(r.status))
        raw=r.read(14000000)
    return json.loads(raw)

def cboe_vix_close(csv_text, target):
    """Cboe's free daily closing VIX CSV; never label a US date as a TW date.

    A strict 5-calendar-day age guard includes US holidays/weekends but
    prevents months-old quotes from showing in a new Taiwan trading session.
    """
    try:
        target_day = dt.date.fromisoformat(target)
        rd = csv.DictReader(io.StringIO(csv_text.lstrip('\ufeff')))
        if not {'DATE', 'CLOSE'}.issubset({str(f).strip().upper() for f in (rd.fieldnames or [])}):return None
        res = []
        for row in rd:
            upper = {str(k).strip().upper(): v for k, v in row.items() if k is not None}
            raw = str(upper.get('DATE') or '').strip()
            try:
                d = dt.datetime.strptime(raw, '%m/%d/%Y').date()
            except ValueError:
                try:d = dt.date.fromisoformat(raw)
                except ValueError:continue
            val = number(upper.get('CLOSE'))
            if val is None or not 0 < val < 200 or d > target_day or (target_day-d).days > 5:continue
            res.append((d,val))
        if not res:return None
        day,val=max(res)
        return {'date':day.isoformat(),'close':round(val,2),'source':'Cboe VIX_History.csv','session':'US daily close'}
    except (ValueError,TypeError,KeyError):return None

def fetch_csv_text(url,timeout=18):
    req=urllib.request.Request(url,headers={'User-Agent':'ChaopanRadar/3.1.1 (public closing data)','Accept':'text/csv'})
    with urllib.request.urlopen(req,timeout=timeout) as resp:
        if resp.status!=200:raise IOError('HTTP status '+str(resp.status))
        return resp.read(2000000).decode('utf-8-sig')

def taifex_foreign_tx_oi(payload, target):
    """Official TAIFEX TX foreign futures *open interest*; strict date/net check.

    Provider field spellings have changed; allow known aliases, never trade volume.
    """
    if not isinstance(payload, list): return None
    def pick(row, *names):
        for name in names:
            if name in row and row[name] not in (None, ''): return row[name]
        return None
    matches=[]
    for row in payload:
        if not isinstance(row, dict): continue
        day=pick(row,'Date','date','日期','DataDate')
        product=str(pick(row,'ContractCode','Contract','Product','商品名稱','商品') or '').strip()
        trader=str(pick(row,'Item','InstitutionalInvestor','Trader','身份別','身分別') or '').strip()
        if date_iso(day)!=target or product not in ('臺股期貨','台股期貨','TX') or trader not in ('外資及陸資','外資','外資及陸資法人'): continue
        long=number(pick(row,'OpenInterest(Long)','OpenInterestLong','OpenInterest(Long)(Lots)','未平倉多方口數'))
        short=number(pick(row,'OpenInterest(Short)','OpenInterestShort','OpenInterest(Short)(Lots)','未平倉空方口數'))
        net=number(pick(row,'OpenInterest(Net)','OpenInterestNet','OpenInterest(Net)(Lots)','未平倉多空淨額口數'))
        if any(x is None or x!=int(x) for x in (long,short,net)) or min(long,short)<0 or net!=long-short: continue
        matches.append({'date':target,'contract':'臺股期貨 TX','trader':'外資及陸資',
          'longLots':int(long),'shortLots':int(short),'netLots':int(net),'unit':'口',
          'source':'TAIFEX institutional futures by contract'})
    return matches[0] if len(matches)==1 else None


def twse_margin_total(payload,target):
    """TWSE market-wide official financing turnover/stock in lots and TWD thousand.

    Never equate an equity subset with the official market subtotal.
    """
    if not isinstance(payload,dict) or payload.get('stat') not in (None,'OK'):return None
    # Legacy public TWSE MI_MARGN JSON: creditTitle/creditFields/creditList.
    # Recent responses may alternatively contain named tables or fields/data.
    title=str(payload.get('creditTitle') or '')
    stamp=re.search(r'\d{2,4}年\d{1,2}月\d{1,2}日', title)
    dated=report_date(payload.get('date')) or (report_date(stamp.group()) if stamp else None)
    if dated != target:return None
    tables=list(payload.get('tables') or [])
    if payload.get('fields') and payload.get('data'):
        tables.append({'fields':payload['fields'],'data':payload['data']})
    if payload.get('creditFields') and payload.get('creditList'):
        tables.append({'fields':payload['creditFields'],'data':payload['creditList']})
    for tab in tables:
        fields=[str(f).strip() for f in tab.get('fields') or []]
        if not all(k in fields for k in ('項目','前日餘額','今日餘額')):continue
        label_idx=fields.index('項目');prev_idx=fields.index('前日餘額');today_idx=fields.index('今日餘額')
        items={}
        for row in tab.get('data') or []:
            if not isinstance(row,list) or len(row)<=max(label_idx,prev_idx,today_idx):continue
            label=str(row[label_idx]).replace(' ','').strip()
            prior=number(row[prev_idx]);today=number(row[today_idx])
            if prior is None or today is None or min(prior,today)<0:continue
            if label.startswith('融資(交易單位)') or label.startswith('融資（交易單位）'):
                items['lots']=(prior,today)
            if label.startswith('融資金額') and ('仟元' in label or '千元' in label):
                items['thousand']=(prior,today)
        if 'lots' in items and 'thousand' in items:
            prev_lots,lots=items['lots'];prev_k,k=items['thousand']
            return {'date':target,'market':'上市','marginLots':int(lots),'marginDeltaLots':int(lots-prev_lots),
             'marginAmountYi':round(k/100000,3),'marginAmountDeltaYi':round((k-prev_k)/100000,3),
             'unitLots':'張','unitAmount':'億元','provisional':True,'source':'TWSE MI_MARGN MS'}
    return None


def tpex_otc_historical_csv(csv_text, target):
    """Official TPEx fallback CSV: named Date / Close / Change, strict date."""
    if not isinstance(csv_text,str) or '<html' in csv_text.lower():return None
    lines = csv_text.lstrip('\ufeff').splitlines()
    header = next((i for i, line in enumerate(lines) if '資料日期' in line and '收市' in line and '漲跌' in line),None)
    if header is None:return None
    for row in csv.DictReader(lines[header:]):
        day = date_iso(row.get('資料日期'))
        if day != target:continue
        close=number(row.get('收市'))
        raw=str(row.get('漲跌') or '').strip().replace('▼','-').replace('▲','+')
        change=number(raw)
        if close is None or change is None or close<=0 or close-change<=0:return None
        return {'date':target,'close':close,'change':change,'pct':round(change/(close-change)*100,2),
                'source':'TPEx official OTC index historical CSV'}
    return None



class _TableRows(HTMLParser):
    """Collect only table cell text, including nested spans, from public HTML."""
    def __init__(self):
        super().__init__();self.rows=[];self.cur=None;self.cell=None;self.depth=0
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.cur=[]
        elif tag in ('td','th') and self.cur is not None:self.cell=[]
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cur is not None and self.cell is not None:
            self.cur.append(''.join(self.cell).strip());self.cell=None
        elif tag=='tr' and self.cur is not None:
            if self.cur:self.rows.append(self.cur)
            self.cur=None


def tpex_margin_html(html,target):
    """Official TPEx margin_bal_result HTML, strict dated layout, amounts in lots.

    Accept only rows with known positions and arithmetic check. No totals synthesized
    from partial coverage. This is a cautious fallback for official HTML documents.
    """
    if not isinstance(html,str) or len(html)<200:return {}
    # Date label may be split by HTML elements; strip tags before scanning.
    plain=re.sub(r'<[^>]*>', ' ', html)
    m=re.search(r'資料日期\s*[:：]?\s*(\d{2,4}[/-]\d{1,2}[/-]\d{1,2})',plain)
    if not m or date_iso(m.group(1))!=target:return {}
    parser=_TableRows();parser.feed(html)
    records={}
    for row in parser.rows:
        if len(row)<15:continue
        code=row[0].strip();name=row[1].strip()
        if not re.fullmatch(SECURITY_CODE,code) or not name:continue
        numbers=[number(row[j]) for j in (2,3,4,5,6,10,11,12,13,14)]
        if any(x is None or x<0 or x!=int(x) for x in numbers):continue
        prev,buy,sell,cash,today,shortprev,shortsell,shortbuy,shortreturn,shorttoday=numbers
        if prev+buy-sell-cash != today:continue
        if shortprev+shortsell-shortbuy-shortreturn != shorttoday:continue
        records['上櫃-'+code]={'date':target,'name':name,'marginPreviousLots':int(prev),
            'marginLots':int(today),'marginDeltaLots':int(today-prev),
            'shortPreviousLots':int(shortprev),'shortLots':int(shorttoday),
            'shortDeltaLots':int(shorttoday-shortprev),'source':'TPEx margin_bal_result (official HTML)',
            'provisional':True}
    return records


def sanitize_retained_stocks(old,out,target):
    """Never reintroduce known misparsed historical dealer=0 for every TWSE stock.

    A same-day previous snapshot is NOT a certificate of validity. Once a new
    all-market official fetch succeeds, it wins. If it fails and previous values
    have all-zero dealer for a large listed stock cohort, quarantine that cohort.
    """
    old_stocks=old.get('stocks') or {}
    group=[v for k,v in old_stocks.items() if k.startswith('上市-') and isinstance(v,dict)
          and v.get('date')==target and re.fullmatch(r'上市-\d{4}',k)]
    suspect=len(group)>=100 and all(number(v.get('dealerLots'))==0 for v in group)
    if suspect:
        out.setdefault('sources',{})['legacy_dealer_quarantine']={
            'status':'rejected','reason':'舊版上市自營商整批零值，疑似誤抓外資自營商欄位'}
    for key,val in old_stocks.items():
        if not isinstance(val,dict) or val.get('date')!=target:continue
        if key.startswith('上市-') and suspect and key not in out.get('stocks',{}):continue
        out.setdefault('stocks',{}).setdefault(key,val)

def build(target, fetch=fetch_json, fetch_text=fetch_csv_text, text_fetch=None):
    """Source-fault isolation with per-endpoint status; no blank-as-zero substitution."""
    if date_iso(target)!=target:raise ValueError('Invalid target trading date')
    compact=target.replace('-','')
    roc_month=f'{int(target[:4])-1911}/{target[5:7]}/{target[8:10]}'
    urls={
      'twse_t86':f'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&date={compact}&selectType=ALLBUT0999',
      'tpex': 'https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading',
      'taiex':f'https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date={compact}',
      'twse_bfi':f'https://www.twse.com.tw/rwd/zh/fund/BFI82U?response=json&dayDate={compact}&type=day',
      'tx':'https://openapi.taifex.com.tw/v1/DailyMarketReportFut',
      'twse_margin':f'https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={compact}&response=json&selectType=ALL',
      'otc':f'https://www.tpex.org.tw/www/zh-tw/afterTrading/indexSummary?date={roc_month}&response=json',
    }
    out={'schema':SCHEMA,'asOf':target,'indices':{},'institutional':{},'stocks':{},'margin':{},'coverage':{},'sources':{},
         'notice':'官方盤後；日期/單位分開核對；缺值不等於零。融資今日餘額暫定，以次日更正為準。'}
    mapping={'twse_t86':lambda x:twse_t86(x,target),'tpex':lambda x:tpex_3insti(x,target),
       'taiex':lambda x:twse_fmtqik(x,target),'twse_bfi':lambda x:twse_bfi(x,target),
       'tx':lambda x:taifex_tx(x,target),'twse_margin':lambda x:twse_margin(x,target),'otc':lambda x:tpex_otc_index(x,target)}
    for key,url in urls.items():
        start=time.monotonic();status='invalid';data=None;reason=None
        try:
            raw=fetch(url)
            data=mapping[key](raw);status='ok' if data else 'invalid'
            if status=='invalid':
                if isinstance(raw,dict):
                    # Keys/column names help identify provider format drift.
                    keys=','.join(str(k) for k in list(raw)[:12])
                    header=raw.get('fields') or raw.get('creditFields') or []
                    header=','.join(str(k) for k in header[:12]) if isinstance(header,list) else ''
                    reason=('未通過格式／日期檢查；payload='+keys+'；fields='+header)[:250]
                elif isinstance(raw,list):
                    header=','.join(str(k) for k in list(raw[0])[:12]) if raw and isinstance(raw[0],dict) else ''
                    reason=('未通過格式／日期檢查；rows='+str(len(raw))+'；fields='+header)[:250]
                else:reason='回傳格式不是可解析的 JSON 表格'
        except Exception as ex:
            LOG.warning('%s skipped: %s',key,str(ex)[:150]);status='error';reason=(type(ex).__name__+': '+str(ex))[:180]
        out['sources'][key]={'status':status,'durationMs':round((time.monotonic()-start)*1000)}
        if reason:out['sources'][key]['reason']=reason
        if key=='otc':out['sources']['otc_primary']={'status':status}
        if key=='twse_margin':
            if data:out['margin'].update(data)
            out['coverage'][key]=len(data or {})
        elif key=='twse_bfi':
            if data:out['institutional']['listed']=data
            out['coverage'][key]=bool(data)
        elif key in ('twse_t86','tpex'):
            if data:out['stocks'].update(data)
            out['coverage'][key]=len(data or {})
        else:
            if data:out['indices'][{'tx':'taifex'}.get(key,key)]=data
            out['coverage'][key]=bool(data)
        if fetch is fetch_json:time.sleep(.1)
    # Optional additional authoritative sources. Noncritical failures do not block trading snapshots.
    # Stock/OTC data must not be replaced by stale or other-product totals.
    if fetch is fetch_json:
        extras={
          'twse_margin_total':(f'https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={compact}&response=json&selectType=MS',twse_margin_total),
          'taifex_foreign_tx':('https://openapi.taifex.com.tw/v1/MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate',taifex_foreign_tx_oi),
        }
        for key,(url,parser) in extras.items():
            try:
                record=parser(fetch(url),target)
                out['sources'][key]={'status':'ok' if record else 'invalid'}
                out['coverage'][key]=bool(record)
                if key=='twse_margin_total' and record:out['marginMarket']=record
                if key=='taifex_foreign_tx' and record:out.setdefault('derivatives',{})['foreignTxOI']=record
            except Exception as ex:
                LOG.warning('%s skipped: %s',key,str(ex)[:150]);out['sources'][key]={'status':'error'};out['coverage'][key]=False
        supplement_futures(out)
    # Official TPEx margin fallback. It remains an optional, independently gated
    # source; never let a layout change corrupt the market panel or the base EOD.
    if fetch is fetch_json:
        try:
            roc=f'{int(target[:4])-1911}/{target[5:7]}/{target[8:10]}'
            url='https://www.tpex.org.tw/web/stock/margin_trading/margin_balance/margin_bal_result.php?l=zh-tw&o=htm&d='+urllib.parse.quote(roc,safe='/')
            text_data=(text_fetch or fetch_text)(url)
            records=tpex_margin_html(text_data,target)
            out.setdefault('margin',{}).update(records)
            out['sources']['tpex_margin']={'status':'ok' if records else 'invalid',
              'detail':'官方同日逐股融資；非市場融資金額總額' if records else '官方頁面格式／日期不符'}
            out['coverage']['tpex_margin']=len(records)
        except Exception as ex:
            out['sources']['tpex_margin']={'status':'error','reason':str(ex)[:120]}
            out['coverage']['tpex_margin']=0
            LOG.warning('tpex_margin skipped: %s',str(ex)[:150])
    # Official TPEx index fallback; a failed primary must not erase other working sources.
    if not out['coverage']['otc']:
        try:
            getter = text_fetch or fetch_text
            record=tpex_otc_historical_csv(getter('https://www.tpex.org.tw/www/zh-tw/indexInfo/inx?response=data'),target)
            if record:out['indices']['otc']=record
            out['sources']['otc_fallback']={'status':'ok' if record else 'invalid'}
            if record:out['sources']['otc']={'status':'ok','detail':'官方同交易日 CSV 備援'};out['coverage']['otc']=True
        except Exception as ex:
            LOG.warning('otc_fallback skipped: %s',str(ex)[:150]);out['sources']['otc_fallback']={'status':'error'}
    # Only fetch live VIX with real I/O, or explicit isolated CSV source injection.
    # text_fetch is the legacy TPEx fallback injectable and is NOT the VIX source.
    if fetch is fetch_json or (fetch_text is not fetch_csv_text and text_fetch is None):
        try:
            record=cboe_vix_close(fetch_text('https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv'),target)
            if record:out['indices']['usVix']=record
            out['sources']['usVix']={'status':'ok' if record else 'invalid'};out['coverage']['usVix']=bool(record)
        except Exception as ex:
            LOG.warning('usVix skipped: %s',str(ex)[:150]);out['sources']['usVix']={'status':'error'};out['coverage']['usVix']=False
    else:out['sources']['usVix']={'status':'not_checked'};out['coverage']['usVix']=False
    refresh_margin_coverage(out)
    return out

def valid_margin_record(code, record, target, sources):
    if not isinstance(code,str) or not isinstance(record,dict) or record.get('date')!=target:return False
    market=code.split('-',1)[0]
    config={'上市':('twse_margin','TWSE MI_MARGN'),'上櫃':('tpex_margin','TPEx margin_bal_result (official HTML)')}.get(market)
    if not config or sources.get(config[0],{}).get('status') not in ('ok','retained') or record.get('source')!=config[1]:return False
    for prefix in ('margin','short'):
        b,p,d=[number(record.get(prefix+suffix)) for suffix in ('Lots','PreviousLots','DeltaLots')]
        if any(v is None or not v.is_integer() or abs(v)>9007199254740991 for v in (b,p,d)) or b<0 or p<0 or b-p!=d:return False
    return True


def refresh_margin_coverage(out):
    # This field explicitly represents listed securities only, not the combined markets.
    out.pop('marginCoverage',None)
    target=out['asOf']
    rows=[v for k,v in out.get('margin',{}).items() if k.startswith('上市-') and valid_margin_record(k,v,target,out.get('sources',{}))]
    if rows:
        bal=sum(int(number(v['marginLots'])) for v in rows)
        prev=sum(int(number(v['marginPreviousLots'])) for v in rows)
        out['marginCoverage']={'date':target,'market':'上市','source':'TWSE MI_MARGN 個股小計（非上市全市場正式餘額）','matchedStocks':len(rows),'marginLotsSubtotal':bal,'marginPreviousLotsSubtotal':prev,'marginDeltaLotsSubtotal':bal-prev,'provisional':True}


def verified_trading_days(target, path=ROOT / 'data' / 'universe.json'):
    """Cross-check days against the real OHLCV calendar, not arbitrary snapshot count.

    If the source file is absent or stale, return [] and do not label N records N days.
    """
    try:
        data=json.loads(path.read_text('utf8'))
        if data.get('asOf')!=target:return []
        counts={}
        for row in (data.get('rows') or [])[:300]:
            for bar in row.get('bars') or []:
                if isinstance(bar,list) and date_iso(bar[0])==bar[0] and bar[0]<=target:
                    counts[bar[0]]=counts.get(bar[0],0)+1
        return sorted(day for day,count in counts.items() if count>=min(100,max(1,len(data.get('rows',[]))//10)))
    except (OSError,ValueError,TypeError,IndexError):return []


def same_session_record(record,target):
    return isinstance(record,dict) and record.get('date')==target


def retained_index_valid(key,record,target):
    if key!='usVix':return same_session_record(record,target)
    # US market has its own trading date; preserve its explicit date and age rule.
    try:
        age=(dt.date.fromisoformat(target)-dt.date.fromisoformat(record['date'])).days
        value=number(record.get('close'))
        return 0<=age<=5 and value is not None and 0<value<200
    except (ValueError,TypeError,KeyError,AttributeError):return False


def institutional_history(out, old):
    """Archive verified net flows (shares), never infer holdings or fill missing dates."""
    target=out['asOf']
    def clean(rows):
        if not isinstance(rows,dict): return {}
        return {k:v for k,v in rows.items() if re.fullmatch(r'(上市|上櫃)-'+SECURITY_CODE,k) and isinstance(v,list) and len(v)==3 and all(type(n) is int and abs(n)<=9007199254740991 for n in v)}
    def snapshot(obj,day):
        rows={}
        for market,source_key,source in [('上市','twse_t86','TWSE T86'),('上櫃','tpex','TPEx 3insti')]:
            if obj.get('sources',{}).get(source_key,{}).get('status') not in ('ok','retained'): continue
            group={k:v for k,v in obj.get('stocks',{}).items() if re.fullmatch(market+'-'+SECURITY_CODE,k) and isinstance(v,dict) and v.get('date')==day and v.get('source')==source}
            if market=='上市' and len(group)>=100 and all(number(v.get('dealerLots'))==0 for v in group.values()): continue
            for k,v in group.items():
                vals=[number(v.get(field)) for field in ('foreignLots','trustLots','dealerLots')]
                if any(n is None or abs(n*1000-round(n*1000))>1e-6 or abs(n*1000)>9007199254740991 for n in vals): continue
                rows[k]=[round(n*1000) for n in vals]
        return rows
    hist={}
    for day,rows in (old.get('institutionalHistory') or {}).items():
        if date_iso(day)==day and day<=target and (v:=clean(rows)): hist[day]=v
    previous=old.get('asOf')
    if previous and date_iso(previous)==previous and previous<=target:
        v=snapshot(old,previous)
        if v: hist.setdefault(previous,{}).update(v)
    current=snapshot(out,target)
    # Prior same-day observations are not proof of a current validated source.
    hist.pop(target,None)
    if current: hist[target]=current
    return {day:hist[day] for day in sorted(hist)[-30:]}


def market_institutional_history(out, old):
    """Archive only official listed-market cash-flow totals, in 億元."""
    target=out['asOf']
    def clean(v,day):
        if not isinstance(v,dict) or v.get('date')!=day or v.get('unit')!='億元' or v.get('source')!='TWSE BFI82U':return None
        fields=('foreign','trust','dealer')
        if any(type(v.get(k)) not in (int,float) or number(v[k]) is None or abs(v[k])>9007199254740 for k in fields):return None
        return {'date':day,'unit':'億元','source':'TWSE BFI82U',**{k:v[k] for k in fields}}
    def snapshot(obj,day):
        if obj.get('sources',{}).get('twse_bfi',{}).get('status') not in ('ok','retained'):return None
        return clean(obj.get('institutional',{}).get('listed'),day)
    history={}
    prior=old.get('marketInstitutionalHistory')
    for day,v in (prior.items() if isinstance(prior,dict) else []):
        if date_iso(day)==day and day<target and (record:=clean(v,day)):history[day]=record
    previous=old.get('asOf')
    if previous and date_iso(previous)==previous and previous<target and (record:=snapshot(old,previous)):history[previous]=record
    if (record:=snapshot(out,target)):history[target]=record
    return {day:history[day] for day in sorted(history)[-30:]}


def save(out, path=DEST):
    if not any(out.get(k) for k in ('stocks','indices','institutional','margin','marginMarket','derivatives')):
        LOG.warning('No verified source passed; retaining existing JSON.');return False
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_file():
        try:
            old=json.loads(path.read_text('utf8'))
            if old.get('asOf','')>out['asOf']:
                LOG.warning('Refuse older snapshot: %s < %s',out['asOf'],old['asOf']);return False
            # Never regress a same-day source from available to missing because an
            # endpoint briefly times out on a scheduled retry.
            if old.get('asOf')==out['asOf']:
                target=out['asOf']
                for key,value in old.get('indices',{}).items():
                    if retained_index_valid(key,value,target):out['indices'].setdefault(key,value)
                for key,value in old.get('institutional',{}).items():
                    if same_session_record(value,target):out['institutional'].setdefault(key,value)
                sanitize_retained_stocks(old,out,out['asOf'])
                for key,value in old.get('margin',{}).items():
                    if valid_margin_record(key,value,target,old.get('sources',{})):
                        out.setdefault('margin',{}).setdefault(key,value)
                if same_session_record(old.get('marginMarket'),target) and not out.get('marginMarket'):
                    out['marginMarket']=old['marginMarket']
                for key,value in (old.get('derivatives') or {}).items():
                    if same_session_record(value,target):out.setdefault('derivatives',{}).setdefault(key,value)
                # A retained status must have corresponding usable, dated content.
                available={
                    'taiex':bool(out['indices'].get('taiex')), 'otc':bool(out['indices'].get('otc')),
                    'tx':bool(out['indices'].get('taifex')), 'usVix':bool(out['indices'].get('usVix')),
                    'twse_bfi':bool(out['institutional'].get('listed')),
                    'twse_t86':sum(k.startswith('上市-') for k in out['stocks']),
                    'tpex':sum(k.startswith('上櫃-') for k in out['stocks']),
                    'twse_margin':sum(k.startswith('上市-') for k in out.get('margin',{})),
                    'tpex_margin':sum(k.startswith('上櫃-') for k in out.get('margin',{})),
                    'twse_margin_total':bool(out.get('marginMarket')),
                    'taifex_foreign_tx':bool(out.get('derivatives',{}).get('foreignTxOI')),
                }
                for key,value in old.get('sources',{}).items():
                    if key == 'twse_t86' and out['sources'].get('legacy_dealer_quarantine'):
                        continue  # never certify a formerly misparsed all-zero dealer cohort
                    if key in available and not available[key]:continue
                    if value.get('status') in ('ok','retained') and out.setdefault('sources',{}).get(key,{}).get('status') not in ('ok','retained'):
                        out['sources'][key]={**value,'status':'retained'}
                if out['sources'].get('legacy_dealer_quarantine') and sum(k.startswith('上市-') for k in out.get('stocks',{}))<100:
                    out['sources']['twse_t86']={'status':'rejected','reason':'舊版上市自營商欄位混淆；等待正式重新核對'}
                    out.setdefault('coverage',{})['twse_t86']=0
                for key,value in old.get('coverage',{}).items():
                    if key in available:continue
                    if not out.setdefault('coverage',{}).get(key):out['coverage'][key]=value
                for key,value in available.items():
                    if out.get('sources',{}).get(key,{}).get('status') in ('ok','retained'):
                        out.setdefault('coverage',{})[key]=value
                    elif key in out.get('coverage',{}):out['coverage'][key]=0 if type(value) is int else False
        except (ValueError,OSError,TypeError):pass
    # Recompute after same-day retention, and discard stale derived fields before checking history.
    refresh_margin_coverage(out)
    target=out['asOf']
    def balances(snapshot, day):
        return {k:int(number(v['marginLots'])) for k,v in snapshot.get('margin',{}).items()
                if valid_margin_record(k,v,day,snapshot.get('sources',{}))}
    history={}
    if 'old' in locals() and isinstance(old,dict):
        prior=old.get('marginHistory')
        if isinstance(prior,dict):
            for k,v in prior.items():
                if date_iso(k)!=k or k>target or not isinstance(v,dict):continue
                history[k]={code:int(n) for code,value in v.items() if (n:=number(value)) is not None and n.is_integer() and 0<=n<=9007199254740991}
        previous_day=old.get('asOf')
        if date_iso(previous_day)==previous_day and previous_day and previous_day<=target:
            prev=balances(old,previous_day)
            if prev:history.setdefault(previous_day,prev)
    # A retained historic same-day entry is not evidence for a missing current source.
    current=balances(out,target)
    history.pop(target,None)
    if current:history[target]=current
    history={k:history[k] for k in sorted(history)[-30:]}
    out['marginHistory']=history
    out['institutionalHistory']=institutional_history(out,old if 'old' in locals() and isinstance(old,dict) else {})
    out['marketInstitutionalHistory']=market_institutional_history(out,old if 'old' in locals() and isinstance(old,dict) else {})
    trading_days=verified_trading_days(target)
    for code,record in out.get('margin',{}).items():
        if not isinstance(record,dict):continue
        for days in (5,20):
            field=f'margin{days}DayDeltaLots'
            record.pop(field,None)
            if code not in current or target not in trading_days:continue
            day_index=trading_days.index(target)
            if day_index<days:continue
            expected=trading_days[day_index-days:day_index+1]
            if any(code not in history.get(day,{}) for day in expected):continue
            record[field]=current[code]-history[expected[0]][code]
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8');tmp.replace(path)
    return True

def supplement_taiex_from_daily(out, path=ROOT / 'data' / 'taiex-daily.json'):
    """Use the independent verified TWSE daily series only for the exact target date."""
    if out.get('indices', {}).get('taiex'): return False
    try:
        raw=json.loads(path.read_text(encoding='utf-8'))
        if raw.get('schema')!='chaopan-taiex-daily-v1' or raw.get('source') not in ('TWSE/TAIEX/MI_5MINS_HIST','TWSE/indicesReport/MI_5MINS_HIST'): return False
        bars=raw['bars']; last=''; closes={}
        if len(bars)<45: return False
        for b in bars:
            d,o,h,l,c,v=b
            if date_iso(d)!=d or d<=last: return False
            if any(isinstance(x,bool) or not isinstance(x,(int,float)) or number(x) is None or x<=0 for x in (o,h,l,c)): return False
            if h<max(o,c) or l>min(o,c) or h<l: return False
            if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or number(v) is None or v<0): return False
            if closes and abs(c/next(reversed(closes.values()))-1)>.35: return False
            closes[d]=c;last=d
        if raw.get('asOf')!=last: return False
        target=out['asOf']; days=list(closes)
        if target not in closes or days.index(target)<1: return False
        c=closes[target]; prior=closes[days[days.index(target)-1]]; change=round(c-prior,2)
        out.setdefault('indices',{})['taiex']={'date':target,'close':c,'change':change,'pct':round(change/prior*100,2),'source':raw['source']}
        sources=out.setdefault('sources',{});sources['taiex_primary']=sources.get('taiex',{'status':'not_checked'});sources['taiex']={'status':'ok','detail':'獨立官方日K同日備援'}
        out.setdefault('coverage',{})['taiex']=True
        return True
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError): return False

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--as-of',required=True);ap.add_argument('--out',type=Path,default=DEST)
    args=ap.parse_args();date=date_iso(args.as_of)
    if not date or date!=args.as_of:ap.error('Require ISO date YYYY-MM-DD')
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    result=build(date)
    supplement_taiex_from_daily(result)
    LOG.info('Source coverage: %s',json.dumps(result['coverage'],ensure_ascii=False))
    saved=save(result,args.out)
    if not saved:LOG.warning('Ancillary feed unavailable; base scanner remains operational')
    # A green GitHub Action is not proof all supplementary sources succeeded.
    summary=os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        try:
            final=json.loads(args.out.read_text('utf8')) if args.out.exists() else result
            with open(summary,'a',encoding='utf8') as stream:
                stream.write('\n### 超盤手｜官方盤後資料來源驗收\n\n')
                stream.write('行情交易日：`'+date+'`；輸出檔案：`'+str(final.get('asOf','無'))+'`；儲存：'+('成功' if saved else '保留原檔')+'\n\n')
                stream.write('| 資料來源 | 狀態 | 筆數／原因 |\n|---|---|---|\n')
                for key,item in sorted(result.get('sources',{}).items()):
                    reason=str(item.get('reason') or item.get('detail') or result.get('coverage',{}).get(key,'—'))
                    reason=reason.replace('\n',' ').replace('|','/').replace('`','')
                    stream.write('| `'+key+'` | '+str(item.get('status','未知'))+' | '+reason[:180]+' |\n')
                stream.write('\n> 顯示「待資料」表示未通過官方來源核對，絕不補造數值。\n')
        except (OSError,ValueError,TypeError) as ex:LOG.warning('Action summary write failed: %s',ex)

if __name__=='__main__':main()
