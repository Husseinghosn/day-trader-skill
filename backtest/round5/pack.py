import json, sys, os, pickle
# usage: pack.py out.pkl files... ; merges into dict sym -> list of (day,o,h,l,c,v) skipping interpolated
out = pickle.load(open(sys.argv[1], 'rb')) if os.path.exists(sys.argv[1]) else {}
for f in sys.argv[2:]:
    for r in json.load(open(f))['data']['results']:
        out[r['symbol']] = [(b['begins_at'][:10], float(b['open_price']), float(b['high_price']), float(b['low_price']),
                             float(b['close_price']), b['volume']) for b in r['bars'] if not b.get('interpolated')]
pickle.dump(out, open(sys.argv[1], 'wb'))
for s, b in out.items():
    print(s, len(b), b[0][0], b[-1][0], b[-1][4], end=' | ')
