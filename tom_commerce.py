"""Offline sourcing evidence and unit economics; no orders or external writes."""
import sqlite3
from contextlib import closing
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from datetime import datetime, timezone
from uuid import uuid4


def number(value):
    try:
        n=Decimal(str(value))
        if not n.is_finite() or not 0<=n<=100000000: raise ValueError('Invalid amount')
        return n
    except (InvalidOperation, TypeError): raise ValueError('Invalid amount') from None


def economics(price, product, shipping, duty, ads, fee_rate, fixed_fee, return_rate, return_loss):
    p,c,s,d,a,f,k,r,l=map(number,(price,product,shipping,duty,ads,fee_rate,fixed_fee,return_rate,return_loss))
    if p<=0 or f>=1 or r>1: raise ValueError('Invalid rates or price')
    # Returned orders earn zero contribution and incur user-estimated total loss.
    net=(1-r)*(p*(1-f)-c-s-d-a-k)-r*l
    denominator=(1-r)*(1-f)
    breakeven=((1-r)*(c+s+d+a+k)+r*l)/denominator if denominator else None
    fmt=lambda x: str(x.quantize(Decimal('.01')))
    return {'expected_profit':fmt(net),'margin_percent':fmt(net/p*100),'break_even_price':fmt(breakeven) if breakeven is not None else None,'status':'estimate_only'}


def source_url(value):
    u=urlsplit(value)
    if u.scheme!='https' or u.username or u.password or u.port not in (None,443) or not u.hostname: raise ValueError('Invalid source URL')
    domains=('alibaba.com','1688.com','aliexpress.com','amazon.com','etsy.com','trendyol.com')
    if not any(u.hostname==d or u.hostname.endswith('.'+d) for d in domains): raise ValueError('Unsupported source')
    return value


class Commerce:
    def __init__(self,path):
        self.path=path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS offers(id TEXT PRIMARY KEY, project TEXT, product TEXT, supplier TEXT, url TEXT, currency TEXT, price TEXT, moq INTEGER, observed TEXT)')
    def record(self,project,product,supplier,url,currency,price,moq):
        for v in (project,product,supplier):
            if not isinstance(v,str) or not v.strip() or len(v)>200: raise ValueError('Invalid text')
        if currency not in ('USD','EUR','TRY','CNY') or type(moq) is not int or not 1<=moq<=1000000: raise ValueError('Invalid quote')
        ident=uuid4().hex
        row=(ident,project,product,supplier,source_url(url),currency,str(number(price)),moq,datetime.now(timezone.utc).isoformat())
        with closing(sqlite3.connect(self.path)) as db, db: db.execute('INSERT INTO offers VALUES(?,?,?,?,?,?,?,?,?)',row)
        return ident
    def offers(self,project):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory=sqlite3.Row
            return [dict(r,verification='unverified',purchase_status='not_authorized') for r in db.execute('SELECT * FROM offers WHERE project=? ORDER BY observed DESC',(project,))]
