"""Offline digital product drafts; no publishing or market-data claims."""
import csv, io, json, zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4


def economics(price, fee_rate, fixed_fee, unit_cost):
    try:
        p,r,f,c = map(lambda x: Decimal(str(x)), (price,fee_rate,fixed_fee,unit_cost))
        if not all(x.is_finite() and 0 <= x <= 1000000 for x in (p,r,f,c)) or r > 1 or p == 0:
            raise ValueError('Invalid assumptions')
    except (InvalidOperation, TypeError):
        raise ValueError('Invalid assumptions') from None
    net = p*(1-r)-f-c
    return {'net':str(net.quantize(Decimal('.01'))), 'margin_percent':str((net/p*100).quantize(Decimal('.01'))), 'status':'estimate_only'}


def create_planner(root, title, habits, tags, days=30):
    if not isinstance(title,str) or not title.strip() or len(title)>140:
        raise ValueError('Invalid title')
    if type(days) is not int or not 1<=days<=366:
        raise ValueError('Invalid days')
    for values,limit in ((habits,20),(tags,13)):
        if not isinstance(values,list) or not 1<=len(values)<=limit or any(not isinstance(v,str) or not v.strip() or len(v)>80 or v.lstrip().startswith(('=','+','-','@')) or any(ord(ch)<32 for ch in v) for v in values):
            raise ValueError('Invalid fields')
        if len(set(v.strip().casefold() for v in values))!=len(values):
            raise ValueError('Duplicate fields')
    buf=io.StringIO(newline=''); writer=csv.writer(buf)
    writer.writerow(['Day',*habits]); writer.writerows([i,*(['']*len(habits))] for i in range(1,days+1))
    listing={'title':title,'tags':tags,'description':f'{days}-day editable CSV habit tracker. Digital file only.','status':'draft','market_validation':'not_performed','rights_review':'required'}
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    folder=root/uuid4().hex; folder.mkdir()
    with zipfile.ZipFile(folder/'customer_product.zip','x',zipfile.ZIP_DEFLATED) as z:
        z.writestr('habit_tracker.csv',buf.getvalue().encode('utf-8-sig'))
        z.writestr('Instructions.txt','Open the CSV in a spreadsheet application. Mark each completed habit in its corresponding row. Save a copy before editing.')
    (folder/'listing_draft.json').write_text(json.dumps(listing,ensure_ascii=False,indent=2),encoding='utf-8')
    return folder
