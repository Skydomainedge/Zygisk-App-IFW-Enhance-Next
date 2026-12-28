#!/usr/bin/env python3
"""Pure reference validator. CLI prints only aggregate statistics, never identifiers."""
import collections, hashlib, json, re, sys
MAX_BYTES=8388608
COMP=re.compile(r'[A-Za-z0-9_]{1,64}/[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+/\.?[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*\Z')
KNOWN=('pref_blacklist','pref_mirrors','pref_system_app','pref_direct_share')
def fail(): raise ValueError('INVALID_BACKUP')
def pairs(rows):
    d={}
    for k,v in rows:
        if k in d: fail()
        d[k]=v
    return d
def validate(data,user):
    if len(data)>MAX_BYTES or type(user)!=int or user<0: fail()
    # Bound depth BEFORE json.loads; honor quoted strings and escaped quotes.
    depth=0; quoted=False; escape=False
    for c in data.decode('utf-8','strict'):
        if quoted:
            if escape: escape=False
            elif c=='\\': escape=True
            elif c=='"': quoted=False
        elif c=='"': quoted=True
        elif c in '[{':
            depth+=1
            if depth>8: fail()
        elif c in ']}': depth-=1
    d=json.loads(data,object_pairs_hook=pairs,parse_constant=lambda _:fail())
    nodes=0
    def walk(v,depth=0):
        nonlocal nodes
        nodes+=1
        if depth>8 or nodes>121024: fail()
        if isinstance(v,str):
            if len(v.encode('utf-16-le','strict'))//2>4096: fail()
            if any(ord(c)<32 or 127<=ord(c)<=159 or 0x202a<=ord(c)<=0x202e or 0x2066<=ord(c)<=0x2069 or ord(c)==0xfeff for c in v): fail()
        elif type(v)==bool: pass
        elif isinstance(v,list):
            if len(v)>20000: fail()
            for x in v: walk(x,depth+1)
        elif isinstance(v,dict):
            for k,x in v.items(): walk(k,depth+1); walk(x,depth+1)
        else: fail()
    walk(d)
    if type(d)!=dict or set(d)!={'settings','components'}: fail()
    s=d['settings'];rows=d['components']
    if type(s)!=dict or len(s)>256 or type(rows)!=list or len(rows)>20000: fail()
    for k,v in s.items():
        if not re.fullmatch('[A-Za-z0-9_.-]{1,128}',k) or type(v)!=str: fail()
        if k in ('pref_blacklist','pref_system_app','pref_direct_share') and v not in ('true','false'): fail()
    seen=set()
    for e in rows:
        if type(e)!=dict or set(e)!={'component','status'} or type(e['component'])!=str or type(e['status'])!=bool: fail()
        c=e['component']
        if not COMP.fullmatch(c) or c in seen: fail()
        seen.add(c)
    return d

def summary(data,d):
    rows=d['components'];s=d['settings'];mode=s.get('pref_blacklist','true')=='true'
    return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'root_fields':2,
        'settings_count':len(s),'settings_string_count':sum(type(v)==str for v in s.values()),
        'settings_true_count':sum(v=='true' for v in s.values()),'settings_false_count':sum(v=='false' for v in s.values()),
        'settings_unknown_count':sum(k not in KNOWN for k in s),'components_count':len(rows),
        'status_true_count':sum(e['status'] for e in rows),'status_false_count':sum(not e['status'] for e in rows),
        'legacy_selected_count':sum(e['status']==mode for e in rows),'tag_counts':dict(collections.Counter(e['component'].split('/')[0] for e in rows)),
        'duplicate_components':0,'control_v1_capacity':256,'control_v1_lossless_compatible':False,
        'capacity_exceeded':len(rows)>256,'real_data_applied':False}
if __name__=='__main__':
    try:
        with open(sys.argv[1],'rb') as f: data=f.read(MAX_BYTES+1)
        d=validate(data,0) # validation context only: no import or device action
        print(json.dumps(summary(data,d),indent=2,sort_keys=True))
    except Exception:
        print('{"result":"REJECT","error":"INVALID_BACKUP"}');sys.exit(2)
