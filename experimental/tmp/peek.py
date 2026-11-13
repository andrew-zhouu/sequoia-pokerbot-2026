import gzip, json, sys
p = sys.argv[1]
with gzip.open(p, 'rt') as f:
    h = json.loads(f.readline()); t = json.loads(f.readline()); y = json.loads(f.readline())
print('entries[0:2]', str(h['entries'][:2])[:300]); print('you', h['you'])
print('seats', str(t['seats'])[:400]); print('fillers', t['fillers'])
hd = t['hands'][0]
print({k: hd[k] for k in hd if k != 'events'})
for e in hd['events'][:34]: print(e)
print('private keys', list(y.keys()), list(y['you'].keys()) if 'you' in y else None)
