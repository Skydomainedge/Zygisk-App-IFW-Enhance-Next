#!/usr/bin/env python3
"""Offline module-only packager. No Android system command or production state access."""
import hashlib,json,pathlib,subprocess,sys,zipfile
R=pathlib.Path(__file__).resolve().parents[1]
FILES=['common.sh','customize.sh','module.prop','post-fs-data.sh','service.sh','skip_mount']
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sorted(x.name for x in (R/'module').iterdir())==sorted(FILES)
for f in FILES:
 if f.endswith('.sh'): subprocess.run(['/bin/sh','-n',str(R/'module'/f)],check=True)
p=subprocess.run([sys.executable,'-B',str(R/'scripts/test_mock.py')],capture_output=True,text=True,timeout=180)
(R/'evidence/tests.log').write_text(p.stdout+p.stderr)
assert p.returncode==0,p.stderr
out=R/'intent_readonly_guard-v1.zip'
assert not out.exists(),'Refuse overwrite: archive already exists'
with zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as z:
 for f in FILES:
  info=zipfile.ZipInfo(f,(2025,1,1,0,0,0));info.create_system=3
  info.external_attr=(0o100700 if f.endswith('.sh') else 0o100600)<<16
  z.writestr(info,(R/'module'/f).read_bytes())
with zipfile.ZipFile(out) as z:
 assert z.testzip() is None and sorted(z.namelist())==sorted(FILES)
 assert not any(x.endswith(('.so','.prop')) and x!='module.prop' for x in z.namelist())
 assert not any('state' in x or x.startswith(('system/','META-INF/')) for x in z.namelist())
 for f in FILES: assert hashlib.sha256(z.read(f)).hexdigest()==h(R/'module'/f)
inputs={str(p.relative_to(R)):h(p) for p in [R/'DESIGN.md',*sorted((R/'scripts').glob('*.py')),*sorted((R/'module').iterdir())]}
receipt=dict(schema=1,scope='OFFLINE_MOCK_AND_MODULE_ZIP_ONLY',tests=json.loads((R/'evidence/mock-tests.json').read_text()),shell_syntax=True,zip_members=FILES,zip_sha256=h(out),inputs=inputs,device_begin_executed=False,device_stable_executed=False,deployed=False,production_writes=False,initializes_or_clears_state=False,guard_packaged=False)
(R/'evidence/receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
paths=[out,R/'evidence/receipt.json',R/'evidence/mock-tests.json',R/'evidence/tests.log',*[R/x for x in inputs]]
(R/'evidence/SHA256SUMS').write_text(''.join(f'{h(p)}  {p.relative_to(R)}\n' for p in paths))
print(json.dumps(dict(zip=str(out),sha256=h(out),cases=len(receipt['tests']['cases']),deployed=False),indent=2))
