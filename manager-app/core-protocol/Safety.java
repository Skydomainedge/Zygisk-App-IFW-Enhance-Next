package managerintegration;
import android.app.*;import android.content.*;import android.view.*;import android.widget.Toast;
import java.util.*;import java.io.*;import java.security.MessageDigest;import org.json.JSONObject;
/** TEST VARIANT: production dispatcher remains denied, regardless of root result. */
public final class Safety {
 public static final String POLICY="READ_ONLY_PRODUCTION_BLOCKED";
 public static final String COMMAND=RootClient.STATUS;
 private static Protocol.Session session=new Protocol.Session();
 private static String sid="",runid=UUID.randomUUID().toString(),last="USER_APPROVED_SESSION_REQUIRED",chain="";
 private static Protocol.ActivationReport lastReport=null;
 private static Context app;private static boolean importing,busy;private static String importSession;
 private static volatile RootClient.Cancel cancel=new RootClient.Cancel();
 private static synchronized void init(Context c){if(app==null){app=c.getApplicationContext();sid=app.getSharedPreferences("root-diagnostic",0).getString("session","");session.fail();}}
 private static String boot() throws Exception {try(BufferedReader r=new BufferedReader(new FileReader("/proc/sys/kernel/random/boot_id"))){return r.readLine();}}
 private static String hex(byte[] a){StringBuilder b=new StringBuilder();for(byte v:a)b.append(String.format(java.util.Locale.ROOT,"%02x",v&255));return b.toString();}
 private static synchronized void audit(String event,RootClient.Result r,String detail) throws Exception {
  JSONObject j=new JSONObject();j.put("event",event);j.put("pid",android.os.Process.myPid());j.put("uid",android.os.Process.myUid());j.put("runid",runid);j.put("session",sid);j.put("time_ms",System.currentTimeMillis());j.put("detail",detail);j.put("previous_hash",chain);
  if(r!=null){j.put("argv",new org.json.JSONArray(Arrays.asList(r.argv)));j.put("category",r.category);j.put("exit",r.exit==null?JSONObject.NULL:r.exit);j.put("errno_text",r.error);j.put("stdout",r.stdout);j.put("stderr",r.stderr);}
  String payload=j.toString();String hash=hex(MessageDigest.getInstance("SHA-256").digest(payload.getBytes("UTF-8")));JSONObject record=new JSONObject();record.put("payload",j);record.put("sha256",hash);
  try(FileOutputStream f=new FileOutputStream(new File(app.getFilesDir(),"root-diagnostic-"+runid+".jsonl"),true)){f.write((record.toString()+"\n").getBytes("UTF-8"));f.getFD().sync();}chain=hash;
 }
 private static void stop(String why){session.fail();last="STOPPED: "+why;app.getSharedPreferences("root-diagnostic",0).edit().putBoolean("stopped",true).commit();try{audit("STOP",null,last);}catch(Exception ignored){}}
 private static Protocol.NativePmsLayer probeNativePms(Context c,String[] detailOut){
  try{
   String pkg=c.getPackageName();
   if(!"com.jakting.shareclean".equals(pkg)&&!"com.jakting.shareclean.debug".equals(pkg)){
    detailOut[0]="UNEXPECTED_PACKAGE:"+pkg;return Protocol.NativePmsLayer.PROBE_ERROR_NO_SELF_DECLARATION;
   }
   android.content.pm.PackageManager pm=c.getPackageManager();
   android.content.pm.PackageInfo pi=pm.getPackageInfo(pkg,android.content.pm.PackageManager.GET_ACTIVITIES);
   if(pi==null||pi.activities==null||pi.activities.length==0){
    detailOut[0]="NO_DECLARED_ACTIVITIES";return Protocol.NativePmsLayer.PROBE_ERROR_NO_SELF_DECLARATION;
   }
   Intent handshake=new Intent(Intent.ACTION_PROCESS_TEXT);
   handshake.setType("text/tigerinthewall");
   List<android.content.pm.ResolveInfo> res=pm.queryIntentActivities(handshake,0);
   if(res==null){detailOut[0]="NULL_RESOLVE_LIST";return Protocol.NativePmsLayer.PROBE_ERROR_EXCEPTION;}
   if(res.isEmpty()){detailOut[0]="HANDSHAKE_FILTERED_EMPTY";return Protocol.NativePmsLayer.ACTIVE_HANDSHAKE_VERIFIED;}
   detailOut[0]="HANDSHAKE_UNFILTERED_COUNT="+res.size();return Protocol.NativePmsLayer.INACTIVE_NOT_FILTERED;
  }catch(Exception e){
   detailOut[0]="EXCEPTION:"+e.getClass().getSimpleName()+":"+e.getMessage();
   return Protocol.NativePmsLayer.PROBE_ERROR_EXCEPTION;
  }
 }
 public static boolean refresh(){
  if(app==null||sid.isEmpty()||session.stopped){last="STOPPED / explicit user-approved new diagnostic session required";return false;}
  long deadline=System.nanoTime()+java.util.concurrent.TimeUnit.SECONDS.toNanos(4);cancel=new RootClient.Cancel();
  String[] pmsDetail=new String[]{""};
  Protocol.NativePmsLayer pmsLayer=probeNativePms(app,pmsDetail);
  try{
   RootClient.Result id=RootClient.command(false,false,deadline,cancel);try{RootClient.requireRoot(id);}finally{audit("root_id",id,"");}
   RootClient.Result modRes=RootClient.probeModules(deadline,cancel);audit("module_probe",modRes,"");
   Protocol.ModuleProbe mod=("ok".equals(modRes.category)&&modRes.stderr.trim().isEmpty())
     ?Protocol.parseModuleProbe(modRes.stdout)
     :new Protocol.ModuleProbe(Protocol.ModuleVariant.UNKNOWN_ERROR,-1,modRes.category+":"+modRes.error);
   RootClient.Result status=RootClient.command(false,true,deadline,cancel);audit("backend_17_fields",status,"");
   if("ok".equals(status.category)&&status.stderr.trim().isEmpty()){
    Map<String,Object> parsed=Protocol.parse(status.stdout);
    session.observe(parsed,boot());
    Protocol.GuardLayer gl=Protocol.classifyGuard(parsed);
    lastReport=Protocol.evaluate(gl,String.valueOf(parsed.get("state"))+"/"+parsed.get("reason")+" gen="+parsed.get("generation")+" pending="+parsed.get("pending"),mod.variant,pmsLayer,pmsDetail[0],mod.ifwXmlCount);
    audit("activation_report",null,lastReport.formatSummary());
    last=status.stdout;
    return true;
   }
   // Separate Guard CLI reachability from bypass-test native status without faking Guard verification.
   Protocol.GuardLayer gl=Protocol.GuardLayer.UNREACHABLE;
   lastReport=Protocol.evaluate(gl,status.category+":"+status.error,mod.variant,pmsLayer,pmsDetail[0],mod.ifwXmlCount);
   audit("activation_report_guard_unreachable",null,lastReport.formatSummary());
   throw new IOException(status.category+": "+status.error);
  }catch(Exception e){
   if(lastReport==null){
    lastReport=Protocol.evaluate(Protocol.GuardLayer.PROTOCOL_ERROR,e.toString(),Protocol.ModuleVariant.UNKNOWN_ERROR,pmsLayer,pmsDetail[0],-1);
   }
   stop(e.toString());return false;
  }
 }
 public static synchronized boolean verifyWriteGate(Context c){
  if(c!=null)init(c);
  if(app==null)return false;
  long deadline=System.nanoTime()+java.util.concurrent.TimeUnit.SECONDS.toNanos(5);cancel=new RootClient.Cancel();
  String[] pmsDetail=new String[]{""};
  Protocol.NativePmsLayer pmsLayer=probeNativePms(app,pmsDetail);
  try{
   RootClient.Result id=RootClient.command(false,false,deadline,cancel);
   try{RootClient.requireRoot(id);}finally{audit("write_gate_root_id",id,"");}
   RootClient.Result modRes=RootClient.probeModules(deadline,cancel);audit("write_gate_module_probe",modRes,"");
   Protocol.ModuleProbe mod=("ok".equals(modRes.category)&&modRes.stderr.trim().isEmpty())
     ?Protocol.parseModuleProbe(modRes.stdout)
     :new Protocol.ModuleProbe(Protocol.ModuleVariant.UNKNOWN_ERROR,-1,modRes.category+":"+modRes.error);
   RootClient.Result status=RootClient.command(false,true,deadline,cancel);audit("write_gate_guard_17",status,"");
   if("ok".equals(status.category)&&status.stderr.trim().isEmpty()){
    Map<String,Object> parsed=Protocol.parse(status.stdout);
    Protocol.validate(parsed,boot());
    Protocol.GuardLayer gl=Protocol.classifyGuard(parsed);
    lastReport=Protocol.evaluate(gl,String.valueOf(parsed.get("state"))+"/"+parsed.get("reason")+" gen="+parsed.get("generation")+" pending="+parsed.get("pending"),mod.variant,pmsLayer,pmsDetail[0],mod.ifwXmlCount);
    last=status.stdout;
    audit("write_gate_report",null,lastReport.formatSummary());
    if(gl==Protocol.GuardLayer.SAFE_LATCHED){
     stop("GUARD_READ_ONLY_SAFE_LATCHED");return false;
    }
    if(mod.variant==Protocol.ModuleVariant.CONFLICTING||mod.variant==Protocol.ModuleVariant.UNKNOWN_ERROR){
     stop("MODULE_VARIANT_INVALID:"+mod.detail);return false;
    }
    return true;
   }
   // If Guard binary absent AND explicit GUARD_DISABLED_TEST_ONLY bypass module is active, allow test-only write with explicit warning.
   Protocol.GuardLayer gl=Protocol.GuardLayer.UNREACHABLE;
   lastReport=Protocol.evaluate(gl,status.category+":"+status.error,mod.variant,pmsLayer,pmsDetail[0],mod.ifwXmlCount);
   audit("write_gate_report_no_guard",null,lastReport.formatSummary());
   if(mod.variant==Protocol.ModuleVariant.GUARD_DISABLED_TEST_ONLY_BYPASS&&pmsLayer==Protocol.NativePmsLayer.ACTIVE_HANDSHAKE_VERIFIED){
    last="WARNING: GUARD_DISABLED_TEST_ONLY BYPASS MODE (guard CLI unreachable)";
    return true;
   }
   stop("GUARD_UNREACHABLE_OR_DENIED:"+status.category+":"+status.error);
   return false;
  }catch(Exception e){
   lastReport=Protocol.evaluate(Protocol.GuardLayer.PROTOCOL_ERROR,e.toString(),Protocol.ModuleVariant.UNKNOWN_ERROR,pmsLayer,pmsDetail[0],-1);
   stop(e.toString());return false;
  }
 }
 public static synchronized boolean allowRestoreAndApply(Context c){
  init(c);
  if(importing||busy){Toast.makeText(c,"BUSY: restore already in progress",Toast.LENGTH_LONG).show();return false;}
  if(!verifyWriteGate(c)){Toast.makeText(c,"RESTORE_BLOCKED\n"+last,Toast.LENGTH_LONG).show();return false;}
  importing=true;
  try{audit("gui_restore_begin",null,lastReport!=null?lastReport.formatSummary():last);}catch(Exception ignored){}
  return true;
 }
 public static synchronized void restoredAndApplied(Context c,boolean appliedOk,String detail){
  init(c);importing=false;
  try{audit(appliedOk?"gui_restore_applied_ok":"gui_restore_apply_failed",null,detail);}catch(Exception ignored){}
  String warn=(lastReport!=null&&lastReport.bypassWarning)?"[BYPASS WARNING] ":"";
  Toast.makeText(c,warn+(appliedOk?"RESTORED_AND_APPLIED_OK: ":"RESTORE_APPLY_FAILED: ")+detail,Toast.LENGTH_LONG).show();
 }
 public static synchronized void recordAudit(String event,String detail){
  try{if(app!=null)audit(event,null,detail);}catch(Exception ignored){}
 }
 public static synchronized boolean allowPrivate(Context c){init(c);if(importing||busy||!refresh()){Toast.makeText(c,POLICY+"\nPRIVATE_IMPORT_BLOCKED\n"+last,Toast.LENGTH_LONG).show();return false;}importing=true;importSession=sid;try{audit("private_import_before",null,last);return true;}catch(Exception e){importing=false;stop("audit failure");return false;}}
 public static synchronized void importFailed(Context c){init(c);importing=false;stop("PRIVATE_IMPORT_FAILURE_POSSIBLE_PARTIAL_CONFIGURATION");Toast.makeText(c,last,Toast.LENGTH_LONG).show();}
 public static void blocked(Context c){Toast.makeText(c,POLICY+"\nProduction IFW apply/remove denied (not applied)",Toast.LENGTH_LONG).show();}
 public static synchronized void restored(Context c){boolean ok=importing&&sid.equals(importSession)&&refresh();importing=false;try{audit("private_import_after",null,last);}catch(Exception e){ok=false;stop("audit failure");}if(!ok)stop("PRIVATE_CONFIGURATION_CHANGED_VERIFICATION_FAILED");Toast.makeText(c,ok?"PRIVATE_CONFIGURATION_RESTORED; "+POLICY+"; NOT_APPLIED":last,Toast.LENGTH_LONG).show();}
 public static void attach(final Activity a){init(a);a.getWindow().getDecorView().setOnLongClickListener(v->{show(a);return true;});}
 private static void work(final Activity a,final boolean path){synchronized(Safety.class){if(busy||importing)return;busy=true;}new Thread(()->{if(path){long end=System.nanoTime()+java.util.concurrent.TimeUnit.SECONDS.toNanos(3);cancel=new RootClient.Cancel();RootClient.Result r=RootClient.command(true,false,end,cancel);synchronized(Safety.class){try{audit("explicit_PATH_diagnostic_only",r,"does not authorize import or clear STOP");last="PATH diagnostic only: "+r.category+"\n"+r.stdout+"\n"+r.stderr;}catch(Exception e){stop(e.toString());}}}else refresh();synchronized(Safety.class){busy=false;}a.runOnUiThread(()->show(a));},"app-root-diagnostic").start();}
 private static void approve(final Activity a){final String nonce=UUID.randomUUID().toString();new AlertDialog.Builder(a).setTitle("Authorize NEW diagnostic session").setMessage("Read-only id + fixed backend status only. No business settings or Root rules changed. Old STOP remains in audit.\nApp PID/UID: "+android.os.Process.myPid()+"/"+android.os.Process.myUid()+"\nNonce: "+nonce).setPositiveButton("Authorize nonce session",(d,w)->{synchronized(Safety.class){if(busy||importing)return;try{audit("user_approved_new_session",null,"nonce="+nonce+"; previous_session="+sid+"; previous_STOP="+session.stopped);sid=nonce;session=new Protocol.Session();if(!app.getSharedPreferences("root-diagnostic",0).edit().putString("session",sid).putBoolean("stopped",false).commit())throw new IOException("session persistence");}catch(Exception e){stop(e.toString());return;}}work(a,false);}).setNegativeButton("Cancel",null).show();}
 public static void show(final Activity a){init(a);String title=(lastReport!=null&&lastReport.bypassWarning)?"WARNING: GUARD_DISABLED_TEST_ONLY (BYPASS)":"Internal safety / Separated Status";String sep=(lastReport!=null)?(lastReport.formatSummary()+"\n\n"):"(No separated activation report yet; refresh session)\n\n";AlertDialog d=new AlertDialog.Builder(a).setTitle(title).setMessage(sep+"Manager local policy: "+POLICY+"\nSession: "+sid+" "+(session.stopped?"STOPPED":"VERIFIED only after successful refresh")+"\nApp PID/UID: "+android.os.Process.myPid()+"/"+android.os.Process.myUid()+"\nRun: "+runid+"\nRaw Guard CLI JSON (executable-only scope):\n"+last+"\nNote: Guard CLI hook_active=false applies ONLY to the Guard CLI binary, NOT system-wide PMS state.").setPositiveButton("Re-read status",(x,w)->work(a,false)).setNeutralButton("New session…",(x,w)->approve(a)).setNegativeButton("Close",null).create();d.show();d.getWindow().getDecorView().setOnLongClickListener(v->{new AlertDialog.Builder(a).setTitle("Explicit diagnostics").setItems(new String[]{"PATH su id (diagnostic only)","Cancel active diagnostic"},(x,w)->{if(w==0)work(a,true);else cancel.cancel();}).show();return true;});}
 public static void addMenu(final Activity a,Menu menu){menu.add(0,0x495457,999,"TEST: Safety status").setOnMenuItemClickListener(item->{show(a);return true;});}
}
