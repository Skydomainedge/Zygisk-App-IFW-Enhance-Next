#!/usr/bin/env python3
"""Check final/static override legality for all MainActivity declared methods.
Reads complete packaged ancestor chain and resolves the platform tail with javap.
Not an ART verifier replacement. Includes the exact prior failing override regression.
"""
import pathlib,re,subprocess,json,argparse

def methods(s):
 out={}
 for flags,sig in re.findall(r'^\.method (.*?) (\S+\([^\n]+)',s,re.M):
  if not sig.startswith(('<init>','<clinit>')):out[sig]=set(flags.split())
 return out

def check(root,androidjar,javap):
 target='com/jakting/shareclean/activity/MainActivity'
 source=(root/(target+'.smali')).read_text();ancestors=[];seen={target}
 current=re.search(r'^\.super L([^;]+);',source,re.M).group(1)
 while (root/(current+'.smali')).is_file():
  assert current not in seen,'cyclic ancestry';seen.add(current)
  text=(root/(current+'.smali')).read_text();ancestors.append((current,methods(text)))
  current=re.search(r'^\.super L([^;]+);',text,re.M).group(1)
 while current:
  assert current not in seen,'cyclic platform ancestry';seen.add(current)
  p=subprocess.run([str(javap),'-classpath',str(androidjar),'-s','-p',current.replace('/','.')],capture_output=True,text=True,check=True)
  text=p.stdout;decl={};lines=text.splitlines()
  for i,line in enumerate(lines):
   if '(' not in line or not line.strip().endswith(';'):continue
   if i+1>=len(lines) or 'descriptor:' not in lines[i+1]:continue
   head=line.strip().split('(')[0].split();name=head[-1];flags=set(head[:-1]);desc=lines[i+1].split('descriptor:',1)[1].strip()
   if name==current.replace('/','.'):continue
   decl[name+desc]=flags
  ancestors.append((current,decl))
  parent=re.search(r'(?:class|interface)\s+\S+\s+extends\s+([\w.$]+)',text)
  current=parent.group(1).replace('.','/') if parent else None
 def violations(declared):
  errors=[]
  for sig,flags in declared.items():
   if 'private' in flags:continue
   for owner,defs in ancestors:
    inherited=defs.get(sig)
    if inherited is None or 'private' in inherited:continue
    if 'final' in inherited:errors.append(owner+'->'+sig+' is final')
    if ('static' in inherited)!=('static' in flags):errors.append(owner+'->'+sig+' static mismatch')
  return errors
 errors=violations(methods(source));assert not errors,errors
 assert ' onResume()V' not in source,'illegal injected onResume must be removed'
 # Regression: re-introducing exactly the old override MUST be rejected.
 rejected=violations({'onResume()V':{'public'}})
 assert any('androidx/fragment/app/y->onResume()V is final' in e for e in rejected),rejected
 create=re.search(r'(?ms)^\.method [^\n]* onCreate\(Landroid/os/Bundle;\)V.*?^\.end method',source).group()
 assert create.count('Safety;->attach(Landroid/app/Activity;)V')==1
 assert 'invoke-static/range {p0 .. p0}' in create
 assert source.count('Safety;->addMenu(')==1
 return {'result':'PASS','checked_class':target,'ancestor_chain':[c for c,_ in ancestors],'declarations_checked':sorted(methods(source)),'violations':errors,'prior_onResume_regression_rejected':rejected,'bootstrap':'existing final MainActivity.onCreate before normal return; no new lifecycle override','scope':'Static final/static override check; not ART runtime verification'}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=pathlib.Path);p.add_argument('androidjar',type=pathlib.Path);p.add_argument('javap',type=pathlib.Path);a=p.parse_args();print(json.dumps(check(a.root,a.androidjar,a.javap),indent=2))
