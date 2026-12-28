#!/usr/bin/env python3
"""Compare real original-UX SAF exports. No config values are printed."""
import json,hashlib,sys,pathlib
if len(sys.argv)!=3:raise SystemExit('usage: compare_exports.py BEFORE.json AFTER.json')
def read(p):
 raw=pathlib.Path(p).read_bytes();x=json.loads(raw)
 assert type(x)==dict and type(x['settings'])==dict and type(x['components'])==list
 settings=x['settings'];assert all(type(k)==str and type(v)==str for k,v in settings.items())
 c={}
 for row in x['components']:
  assert type(row)==dict and type(row.get('component'))==str and type(row.get('status'))==bool
  assert row['component'] not in c,'duplicate component'
  c[row['component']]=row['status']
 normalized={'settings':settings,'components':[{'component':k,'status':c[k]} for k in sorted(c)]}
 canonical=json.dumps(normalized,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
 return x,normalized,hashlib.sha256(raw).hexdigest(),hashlib.sha256(canonical).hexdigest()
a,an,ah,ac=read(sys.argv[1]);b,bn,bh,bc=read(sys.argv[2]);ok=an==bn
print(json.dumps({'fields_equal':ok,'settings_count_before':len(a['settings']),'settings_count_after':len(b['settings']),'components_before':len(a['components']),'components_after':len(b['components']),'raw_sha256_before':ah,'raw_sha256_after':bh,'canonical_sha256_before':ac,'canonical_sha256_after':bc},indent=2))
raise SystemExit(0 if ok else 1)
