import csv,io,json,zipfile,re,datetime as dt,urllib.request
from bisect import bisect_right
TODAY=dt.date.today()
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=120).read()

def treasury():
    y2,y10={},{}
    for y in range(2002,TODAY.year+1):
        u=f'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv'
        try:
            for r in csv.DictReader(io.StringIO(get(u).decode('utf-8-sig'))):
                d=dt.datetime.strptime(r['Date'],'%m/%d/%Y').date()
                if r.get('2 Yr'): y2[d]=float(r['2 Yr'])
                if r.get('10 Yr'): y10[d]=float(r['10 Yr'])
        except Exception as e:  # a new year has no data until its first trading day
            if y<TODAY.year: raise
            print(f'No Treasury data for {y} yet: {e!r}')
    return y2,y10

def fed_rate():
    j=json.loads(get(f'https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate=2002-01-01&endDate={TODAY}'))
    return {dt.date.fromisoformat(r['effectiveDate']):float(r['percentRate']) for r in j['refRates']}

def balance_sheet():  # Fed H.4.1 total assets. This download page closes 1 July 2027.
    z=zipfile.ZipFile(io.BytesIO(get('https://www.federalreserve.gov/datadownload/Output.aspx?rel=H41&filetype=zip')))
    x=z.read(next(n for n in z.namelist() if n.endswith('data.xml'))).decode()
    s=re.search(r'SERIES_NAME="RESPPMA_N\.WW".*?</(?:\w+:)?Series>',x,re.S).group(0)
    out={}
    for tag in re.findall(r'<(?:\w+:)?Obs [^>]*>',s):
        a=dict(re.findall(r'(\w+)="([^"]*)"',tag))
        v=float(a.get('OBS_VALUE',0))
        if v>0: out[dt.date.fromisoformat(a['TIME_PERIOD'])]=v
    return out

def monthly(d,mean=False):
    m={}
    for k in sorted(d):
        if k.year>=2002: m.setdefault((k.year,k.month),[]).append(d[k])
    return {k:(sum(v)/len(v) if mean else v[-1]) for k,v in m.items()}

def ranks(m):  # each value compared only with its own past
    seen,out=[],{}
    for k in sorted(m):
        seen.append(m[k]); out[k]=bisect_right(sorted(seen),m[k])/len(seen)
    return out

def build(y2,y10,ff,bs):
    b=monthly(bs,True)
    walg={(y,mo):-(v/b[(y-1,mo)]-1) for (y,mo),v in b.items() if (y-1,mo) in b}
    parts=[(.35,ranks(monthly(y10))),(.35,ranks(monthly(ff))),(.10,ranks(monthly(y2))),(.11,ranks(walg))]
    hist=[]
    for k in sorted(parts[0][1]):
        if k<(2003,1): continue
        z=sum(w*r.get(k,.5) for w,r in parts)/sum(w for w,_ in parts)
        hist.append([f'{k[0]}-{k[1]:02d}',round(min(1,max(0,.5+(z-.478)*1.14)),3)])
    return hist

if __name__=='__main__':
    y2,y10=treasury(); ff=fed_rate(); bs=balance_sheet()
    for name,d,age in (('2yr',y2,10),('10yr',y10,10),('fed rate',ff,10),('balance sheet',bs,21)):
        if (TODAY-max(d)).days>age: raise SystemExit(f'{name} data is stale')
    h=build(y2,y10,ff,bs)
    json.dump({'updated':str(TODAY),'value':h[-1][1],'history':h},open('liquidity.json','w'),separators=(',',':'))
