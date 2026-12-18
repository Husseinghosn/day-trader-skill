import sys,json,glob,collections,pickle,datetime
from zoneinfo import ZoneInfo
NY=ZoneInfo('America/New_York')
data=collections.defaultdict(dict)  # data[day][sym] = {slot:(o,h,l,c,v)}
interp=collections.Counter()
for f in sorted(glob.glob(sys.argv[1] + '/*.json' if len(sys.argv) > 1 else 'raw/*.json')):
    for r in json.load(open(f))['data']['results']:
        s=r['symbol']
        for b in r['bars']:
            t=datetime.datetime.fromisoformat(b['begins_at'].replace('Z','+00:00')).astimezone(NY)
            day=t.date().isoformat()
            slot=((t.hour*60+t.minute)-(9*60+30))//5
            if slot<0 or slot>=78 or t.minute%5: continue
            if b.get('interpolated'):
                interp[(day,s)]+=1; continue
            data[day].setdefault(s,{})[slot]=tuple(float(b[k]) for k in ('open_price','high_price','low_price','close_price'))+(int(b['volume'] or 0),)
days=sorted(data)
print(len(days),days[0],days[-1])
nb=collections.Counter(len(data[d].get('F',{})) for d in days); print('F bars/day',nb)
print('symbol-days with interpolated bars',len(interp), sum(interp.values()))
pickle.dump({'data':dict(data),'interp':dict(interp)},open('bars.pkl','wb'))
