#!/usr/bin/env python3
# Host-only fake Android API. Executes the real vendored-and-patched ServerProxy source.
import pathlib,subprocess,json,os
test=os.environ.get('GUARD_BYPASS_SCENARIO_TEST')=='1'
D=pathlib.Path(__file__).resolve().parent;latest=json.loads((D/('LATEST-GUARD_DISABLED_TEST_ONLY.json' if test else 'LATEST.json')).read_text());O=D/'build'/latest['run_id'];G=O/'contract-src';C=O/'contract-classes';G.mkdir(exist_ok=True);C.mkdir(exist_ok=True)
src={
'android/os/RemoteException.java':'package android.os; public class RemoteException extends Exception {}',
'android/os/Parcel.java':'package android.os; public class Parcel {}',
'android/os/IInterface.java':'package android.os; public interface IInterface { IBinder asBinder(); }',
'android/os/IBinder.java':'''package android.os; public interface IBinder { interface DeathRecipient{} boolean transact(int c,Parcel d,Parcel r,int f)throws RemoteException; void linkToDeath(DeathRecipient d,int f)throws RemoteException;boolean unlinkToDeath(DeathRecipient d,int f);String getInterfaceDescriptor()throws RemoteException;boolean pingBinder();boolean isBinderAlive(); }''',
'android/os/Binder.java':'''package android.os; public class Binder implements IBinder { public boolean transact(int c,Parcel d,Parcel r,int f)throws RemoteException{return onTransact(c,d,r,f);}protected boolean onTransact(int c,Parcel d,Parcel r,int f)throws RemoteException{return false;}public void linkToDeath(DeathRecipient d,int f){}public boolean unlinkToDeath(DeathRecipient d,int f){return true;}public void attachInterface(IInterface o,String d){}public IInterface queryLocalInterface(String d){return null;}public String getInterfaceDescriptor(){return "test";}public boolean pingBinder(){return true;}public boolean isBinderAlive(){return true;} }''',
'android/util/Log.java':'package android.util; public class Log { public static int d(String t,String s){return 0;}public static int e(String t,String s,Throwable e){return 0;}public static int w(String t,String s,Throwable e){return 0;} }',
'Contracts.java':'''import android.os.*;import com.github.kr328.magic.aidl.*;
public class Contracts {
 public interface Old extends IInterface {void query(int flags);class Stub {static final int TRANSACTION_query=21;}}
 public interface New extends IInterface {void query(long flags);class Stub {static final int TRANSACTION_query=34;}}
 public static class Both implements Old,New {final IBinder b;Both(IBinder b){this.b=b;}public IBinder asBinder(){return b;}@TransactProxy public void query(int f){}@TransactProxy public void query(long f){}}
 static int original,proxy;static Parcel data=new Parcel(),reply=new Parcel();
 static class Counting extends Binder {final boolean replacement;Counting(boolean r){replacement=r;}protected boolean onTransact(int c,Parcel d,Parcel r,int f){if(d!=data||r!=reply||f!=0)throw new AssertionError("Parcel/flags changed");if(replacement)proxy++;else original++;return replacement;}}
 public static void main(String[]args)throws Exception {
  Both orig=new Both(new Counting(false)),replacement=new Both(new Counting(true));
  IBinder old=ServerProxy.createFactory(Old.class,Both.class,false).create(orig,replacement);
  if(!old.transact(21,data,reply,0)||old.transact(34,data,reply,0))throw new AssertionError("old map");
  IBinder modern=ServerProxy.createFactory(New.class,Both.class,false).create(orig,replacement);
  if(!modern.transact(34,data,reply,0)||modern.transact(21,data,reply,0))throw new AssertionError("new map");
  if(original!=2||proxy!=2)throw new AssertionError("exactly once");
  if(modern.transact(0x5f444d50,data,reply,0)||modern.transact(0x5f434d44,data,reply,0))throw new AssertionError("dump/shell routed");
  if(original!=4||proxy!=2)throw new AssertionError("dump/shell fallback exactly once");
  if(((Binder)modern).queryLocalInterface("kr328.magic")!=null || ((Binder)modern).queryLocalInterface("test")!=null)throw new AssertionError("private interface exposed");
  if(!modern.getInterfaceDescriptor().equals("test"))throw new AssertionError();
  if(!com.github.kr328.ifw.BusinessActivation.isApproved())throw new AssertionError("operator production approval missing");
  System.out.println("PASS real ServerProxy old-int/new-long reflective selection, unmatched/dump/shell direct fallback, no kr328.magic interface exposure, original Parcel identity, exactly-once, operator-approved production (native ART gate remains mandatory)");
 }
}'''}
for n,s in src.items():p=G/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s+'\n')
import sys
sys.path.insert(0,str(D.parent))
import toolchain as tc
TC=tc.resolve_toolchain()
J=TC['java_home']/'bin';ann=TC['annotation_jar']
aidl=D/'src/com/github/kr328/magic/aidl';sources=sorted(G.rglob('*.java'))+sorted(aidl.glob('*.java'))+[D/'src/com/github/kr328/ifw/BusinessActivation.java']
commands=[[str(J/'javac'),'-proc:none','--release','17','-cp',str(ann),'-d',str(C),*map(str,sources)],[str(J/'java'),'-cp',str(C)+os.pathsep+str(ann),'Contracts']]
results=[]
for a in commands:
 p=subprocess.run(a,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=45);results.append({'argv':a,'exit':p.returncode,'output':p.stdout});print(p.stdout,end='');p.check_returncode()
# Check the business Proxy retained both 64-bit and 32-bit flags, without narrowing.
p=subprocess.run([str(J/'javap'),'-classpath',str(O/'classes'),'-c','-s','com.github.kr328.ifw.Proxy'],text=True,stdout=subprocess.PIPE,check=True)
assert 'l2i' not in p.stdout
for name in ['queryIntentActivities','queryIntentActivityOptions','queryIntentServices']:
 lines=[s for s in p.stdout.splitlines() if 'public android.content.pm.ParceledListSlice' in s and name+'(' in s]
 assert len(lines)==2 and any('long' in s for s in lines) and any('long' not in s for s in lines),name
(O/'contract-results.json').write_text(json.dumps({'status':'PASS_HOST_MOCK_NOT_ANDROID','steps':results,'proxy_int_long_no_l2i':True},indent=2)+'\n')
print('PASS all three business query overload pairs preserved; no long-to-int narrowing bytecode')
