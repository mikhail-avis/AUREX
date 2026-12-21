"""Recovered scanner port: bf46a7e078b5a5533e282f71464a18310e16aff5.
Independent AUREX identity; no model, shell or commerce access.
"""
from contextlib import contextmanager
import hashlib
import json
import re
import sqlite3
import time
from pathlib import Path
import httpx

ENDPOINT = 'https://api.github.com/search/issues'
QUERY = 'is:issue is:open label:bounty'
MAX_BYTES = 2_000_000
INTERVAL = 900
MAX_LEADS = 1000
URL = re.compile(r'https://github\.com/[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/issues/([1-9][0-9]{0,17})\Z')
AMOUNT = re.compile(r'\bAUD\s+([0-9]{1,7})(?:\.([0-9]{1,2}))?(?![\d.,])\b', re.ASCII | re.I)

class Denied(Exception): pass
class SourceError(Exception): pass
class Deferred(Exception):
    def __init__(self, seconds=INTERVAL):
        self.seconds = seconds
        super().__init__('Scan deferred by persistent rate limit')

def authorize(operation):
    if type(operation) is not str or operation != 'research.github_bounties':
        raise Denied('Operation not granted in this read-only candidate')
    return True

def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def parse_leads(payload):
    if not isinstance(payload, dict) or payload.get('incomplete_results') is not False or not isinstance(payload.get('items'), list) or len(payload['items']) > 20:
        raise SourceError('Incomplete or malformed source response')
    leads = []
    seen = set()
    for item in payload['items']:
        if not isinstance(item, dict) or item.get('state') != 'open' or 'pull_request' in item:
            continue
        ident, number, url, title, labels = (item.get(k) for k in ('id','number','html_url','title','labels'))
        if (type(ident) is not int or not 0 < ident < 2**63 or type(number) is not int or not 0 < number < 2**63
                or not isinstance(url,str) or not isinstance(title,str) or len(title)>500 or not isinstance(labels,list)):
            continue
        match = URL.fullmatch(url)
        if not match or int(match[1]) != number or any(part in ('.','..') for part in url.split('/')[3:5]):
            continue
        if not any(isinstance(label,dict) and label.get('name') == 'bounty' for label in labels):
            continue
        amounts = list(AMOUNT.finditer(title))
        cents = None
        if len(amounts)==1 and len(re.findall(r'\bAUD\b',title,re.I))==1 and not re.search(r'[$€£]|\b(?:USD|EUR|GBP|CAD|NZD)\b',title,re.I):
            m=amounts[0]; candidate=int(m[1])*100+int((m[2] or '').ljust(2,'0'))
            if 0 < candidate <= 100_000_000: cents=candidate
        if ident in seen:
            raise SourceError('Duplicate provider identity in response')
        seen.add(ident)
        evidence={'provider_id':ident,'url':url,'advertised_aud_cents':cents,'status':'unverified_lead'}
        leads.append({**evidence,'evidence_sha256':_digest(evidence)})
    return leads

def _retry(headers):
    raw=headers.get('retry-after','')
    if raw.isascii() and raw.isdigit() and len(raw)<=8:
        return max(INTERVAL,int(raw))
    return 3600

def fetch_leads(transport=None):
    authorize('research.github_bounties')
    try:
        with httpx.Client(transport=transport, timeout=10.0, trust_env=False, follow_redirects=False,
                          headers={'User-Agent':'AUREX/0.1.0','Accept':'application/vnd.github+json','Accept-Encoding':'identity'}) as client:
            with client.stream('GET', ENDPOINT, params={'q':QUERY,'per_page':20,'sort':'updated','order':'desc'}) as response:
                if response.status_code in (403,429): raise Deferred(_retry(response.headers))
                if response.status_code != 200: raise SourceError('Provider returned non-success status')
                if response.headers.get('content-encoding','identity').lower()!='identity':
                    raise SourceError('Compressed responses not accepted')
                data=bytearray()
                deadline=time.monotonic()+20
                for chunk in response.iter_raw(chunk_size=65536):
                    if len(data)+len(chunk)>MAX_BYTES or time.monotonic()>deadline:
                        raise SourceError('Provider response exceeded bounds')
                    data.extend(chunk)
    except httpx.HTTPError as exc:
        raise SourceError('Provider transport failed') from exc
    try: payload=json.loads(data)
    except (ValueError,RecursionError) as exc: raise SourceError('Invalid provider JSON') from exc
    return parse_leads(payload)

def check_state_path(path):
    paths = [path, *path.parents]
    paths += [path.with_name(path.name + suffix) for suffix in ('-wal','-shm','-journal')]
    for p in paths:
        try:
            s = p.lstat()
        except FileNotFoundError:
            continue
        if p.is_symlink() or getattr(s,'st_file_attributes',0)&1024:
            raise Denied('Linked state path refused')
        if p.is_file() and s.st_nlink != 1:
            raise Denied('Hard-linked state file refused')

class Store:
    def __init__(self,path):
        self.path=Path(path)
        check_state_path(self.path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables:
                if tables != {'aurex_identity','leads','scan_state'}:
                    raise Denied('Foreign database refused')
                identity=c.execute('SELECT name FROM aurex_identity WHERE id=1').fetchone()
                if not identity or identity[0]!='aurex-scanner-v1':
                    raise Denied('Foreign database identity refused')
            schema='''CREATE TABLE IF NOT EXISTS aurex_identity(id INTEGER PRIMARY KEY CHECK(id=1), name TEXT NOT NULL);
            INSERT OR IGNORE INTO aurex_identity VALUES(1,'aurex-scanner-v1');
            CREATE TABLE IF NOT EXISTS leads(provider_id INTEGER PRIMARY KEY,url TEXT NOT NULL,advertised_aud_cents INTEGER,status TEXT NOT NULL,evidence_sha256 TEXT NOT NULL,last_seen INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS scan_state(id INTEGER PRIMARY KEY CHECK(id=1),next_at INTEGER NOT NULL,last_status TEXT NOT NULL);
            INSERT OR IGNORE INTO scan_state VALUES(1,0,'never_run');'''
            for statement in schema.split(';'):
                if statement.strip(): c.execute(statement)
    @contextmanager
    def db(self):
        check_state_path(self.path)
        c=sqlite3.connect(self.path,timeout=10)
        try:
            c.row_factory=sqlite3.Row
            with c: yield c
        finally: c.close()
    def recover_claim(self):
        from .scanner_owner import abandoned
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            state=c.execute('SELECT last_status FROM scan_state WHERE id=1').fetchone()[0]
            if state.startswith('started'):
                if not abandoned(state):
                    raise Denied('Scanner owner active or uncertain')
                c.execute("UPDATE scan_state SET last_status='interrupted' WHERE id=1")
    def claim(self,now):
        from .scanner_owner import new_claim
        self.recover_claim()
        token=new_claim()
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT next_at,last_status FROM scan_state WHERE id=1').fetchone()
            if r[1].startswith('started'): raise Denied('Scanner already claimed')
            if now<r[0]: raise Deferred(r[0]-now)
            c.execute("UPDATE scan_state SET next_at=?,last_status=? WHERE id=1",(now+INTERVAL,token))
        return token
    def _fence(self,c,token):
        from .scanner_owner import identity
        import os
        state=c.execute('SELECT last_status FROM scan_state WHERE id=1').fetchone()[0]
        if not isinstance(token,str) or token!=state or not token.startswith(f"started:{os.getpid()}:") or token.split(":",3)[-1]!=identity(os.getpid()):
            raise Denied('Stale or foreign scanner claim')
    def failed(self,now,seconds,status,*,token=None):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._fence(c,token)
            c.execute('UPDATE scan_state SET next_at=max(next_at,?),last_status=? WHERE id=1',(now+seconds,status))
    def ingest(self,leads,now,*,token=None):
        count=0
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._fence(c,token)
            for lead in leads:
                ident=lead['provider_id']
                count+=c.execute('INSERT OR IGNORE INTO leads VALUES(?,?,?,?,?,?)',(ident,lead['url'],lead['advertised_aud_cents'],lead['status'],lead['evidence_sha256'],now)).rowcount
                c.execute('UPDATE leads SET url=?,advertised_aud_cents=?,status=?,evidence_sha256=?,last_seen=? WHERE provider_id=?',(lead['url'],lead['advertised_aud_cents'],lead['status'],lead['evidence_sha256'],now,ident))
            c.execute('DELETE FROM leads WHERE last_seen<? OR provider_id NOT IN (SELECT provider_id FROM leads ORDER BY last_seen DESC,provider_id LIMIT ?)',(now-7*86400,MAX_LEADS))
            c.execute("UPDATE scan_state SET last_status='completed' WHERE id=1")
        return count
    def status(self):
        with self.db() as c:
            r=dict(c.execute('SELECT next_at,last_status FROM scan_state WHERE id=1').fetchone())
            if r['last_status'].startswith('started:'): r['last_status']='started'
            return {**r,'lead_count':c.execute('SELECT count(*) FROM leads').fetchone()[0],
                    'actual_profit_cents':None,'inference_enabled':False,'commercial_execution_enabled':False}
    def leads(self):
        with self.db() as c:
            return [dict(r) for r in c.execute('SELECT * FROM leads ORDER BY last_seen DESC,provider_id LIMIT 100')]

def scan(store,transport=None,now=None):
    authorize('research.github_bounties')
    now=int(time.time()) if now is None else now
    if type(now) is not int or now<0: raise ValueError('Invalid scan clock')
    token=store.claim(now)
    try: leads=fetch_leads(transport)
    except Deferred as exc:
        store.failed(now,exc.seconds,'rate_limited',token=token);raise
    except SourceError:
        store.failed(now,INTERVAL,'source_error',token=token);raise
    count=store.ingest(leads,now,token=token)
    return {'new_leads':count,'observed_leads':len(leads),'classification':'unverified_leads','actual_profit_cents':None}

def value_opportunity(*,reward_cents,fee_cents,upfront_cents,other_cost_cents,probability_bps,minutes,capability_available):
    values=(reward_cents,fee_cents,upfront_cents,other_cost_cents,probability_bps,minutes)
    if any(type(v) is not int or not 0<=v<=100_000_000 for v in values) or not 0<=probability_bps<=10000 or minutes<1 or type(capability_available) is not bool:
        raise ValueError('Invalid scenario assumptions')
    expected=((reward_cents-fee_cents)*probability_bps)//10000-upfront_cents-other_cost_cents
    eligible=upfront_cents==0 and capability_available and expected>0
    return {'status':'unverified_scenario','expected_net_cents':expected,'expected_net_cents_per_hour':expected*60//minutes,
            'eligible_for_review':eligible,'executable':False,'actual_profit_cents':None}
