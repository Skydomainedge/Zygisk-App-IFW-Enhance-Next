import copy,json,pathlib,subprocess,sys,os
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from validate import validate
ROOT=pathlib.Path(__file__).resolve().parents[1]
base={'settings':{'pref_blacklist':'false','pref_direct_share':'false','unknown_future':'false','pref_mirrors':'0'},'components':[{'component':'1_share/com.example.app/.Main','status':True},{'component':'3_view/com.example.app/com.example.app.Other','status':False}]}
cases=[]
def add(name,obj,ok=True):cases.append((name,json.dumps(obj,ensure_ascii=True).encode(),ok))
add('false-and-unknown-retained',base)
x=copy.deepcopy(base);x['settings']['pref_blacklist']='true';add('blacklist',x)
x=copy.deepcopy(base);x['settings']['pref_direct_share']='true';add('directshare',x)
x=copy.deepcopy(base);x['settings']['unknown_future']='中文😀';add('unicode-setting',x)
x=copy.deepcopy(base);x['components'][0]['component']='future_tag/com.example.app/.Main';add('unknown-tag-retained',x)
x=copy.deepcopy(base);x['components']=[{'component':f'1_share/com.example.app/.C{i}','status':bool(i%2)} for i in range(437)];add('over-v1-capacity-no-truncation',x)
for name,modify in [
 ('duplicate-component',lambda x:x['components'].append(x['components'][0])),
 ('conflicting-component',lambda x:x['components'].append(dict(x['components'][0],status=False))),
 ('status-string',lambda x:x['components'][0].update(status='true')),
 ('settings-bool',lambda x:x['settings'].update(pref_blacklist=False)),
 ('settings-invalid',lambda x:x['settings'].update(pref_blacklist='FALSE')),
 ('shell',lambda x:x['components'][0].update(component='1_share/com.example.app/.M;id')),
 ('bidi',lambda x:x['settings'].update(unknown_future='x\u202ey')),
 ('surrogate',lambda x:x['settings'].update(unknown_future='\ud800')),
 ('control',lambda x:x['settings'].update(unknown_future='\n')),
 ('long-string',lambda x:x['settings'].update(unknown_future='a'*4097)),
 ('extra-root',lambda x:x.update(user=0)),
 ('too-many-entries',lambda x:x.update(components=[{'component':f'1_share/com.example.app/.C{i}','status':True} for i in range(20001)]))]:
 x=copy.deepcopy(base);modify(x);add(name,x,False)
for name,b in [('duplicate-key',b'{"settings":{},"settings":{},"components":[]}'),('deep',b'['*20+b']'*20),('invalid-utf8',b'\xff'),('trailing',json.dumps(base).encode()+b'x'),('trailing-comma',b'{"settings":{},"components":[],}'),('oversize',b' '*8388609),('number',b'{"settings":{"x":1},"components":[]}')]:cases.append((name,b,False))
results=[]
for name,b,ok in cases:
 try: d=validate(b,10);py=True
 except (ValueError,UnicodeError,RecursionError):py=False
 r=subprocess.run(['java','-cp',os.environ.get('HOST_CLASSES',str(ROOT/'build/classes')),'HostTest'],input=b,capture_output=True,timeout=15)
 j=r.returncode==0
 if py!=ok or j!=ok:raise SystemExit(f'fixture failed: {name} python={py} java={j} expected={ok}')
 if ok:
  expected=f"OK {len(d['components'])} {len(d['settings'])} {sum(e['status']==(d['settings'].get('pref_blacklist','true')=='true') for e in d['components'])} 10 {str(d['settings'].get('pref_direct_share')=='true').lower()}"
  if r.stdout.decode().strip()!=expected:raise SystemExit('fixture summary mismatch: '+name)
 results.append({'fixture':name,'passed':True})
print(json.dumps({'result':'PASS','fixture_count':len(results),'cases':results},indent=2))
