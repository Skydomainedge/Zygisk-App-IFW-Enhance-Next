package managerintegration;
import java.io.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
/** App-owned exec only. No exists/stat/open preflight and no root proxy. */
public final class RootClient {
 public static final String STATUS="/data/adb/intent-tools-boot-guard/bin/status --protocol 1";
 public static final String MODULE_PROBE="p=0;b=0;x=0;"
   +"if [ -d /data/adb/modules/intent_startup_observer ] && [ ! -e /data/adb/modules/intent_startup_observer/disable ] && [ ! -e /data/adb/modules/intent_startup_observer/remove ]; then p=1; fi;"
   +"if [ -d /data/adb/modules/intent_guard_disabled_scenario_test ] && [ ! -e /data/adb/modules/intent_guard_disabled_scenario_test/disable ] && [ ! -e /data/adb/modules/intent_guard_disabled_scenario_test/remove ]; then b=1; fi;"
   +"if [ -d /data/system/ifw ]; then x=$(ls -1 /data/system/ifw/*.xml 2>/dev/null | wc -l); fi;"
   +"printf 'prod_enabled=%d\\nbypass_enabled=%d\\nifw_xml_count=%d\\n' \"$p\" \"$b\" \"$x\"";
 public static final class Result {
  public String category="ok", error="", stdout="", stderr=""; public Integer exit;
  public final String[] argv;
  Result(String[] a){argv=a.clone();}
 }
 public static final class Cancel {public volatile boolean cancelled; public void cancel(){cancelled=true;}}
 private static final class Drain implements Callable<String> {
  final InputStream in; final AtomicBoolean overflow;
  Drain(InputStream i,AtomicBoolean o){in=i;overflow=o;}
  public String call() throws Exception {ByteArrayOutputStream b=new ByteArrayOutputStream();byte[] a=new byte[1024];int n;while((n=in.read(a))!=-1){int take=Math.min(n,8192-b.size());if(take>0)b.write(a,0,take);if(take<n){overflow.set(true);break;}}return b.toString("UTF-8");}
 }
 public static Result execute(String[] argv,long deadline,Cancel cancel) {
  Result r=new Result(argv);Process p=null;ExecutorService readers=Executors.newFixedThreadPool(2, task->{Thread t=new Thread(task,"root-output");t.setDaemon(true);return t;});
  Future<String> out=null,err=null;AtomicBoolean overflow=new AtomicBoolean();
  try {
   if(cancel.cancelled||System.nanoTime()>=deadline)throw new TimeoutException("cancelled/deadline before spawn");
   final java.util.concurrent.atomic.AtomicReference<Process> spawned=new java.util.concurrent.atomic.AtomicReference<>();
   final AtomicBoolean abandoned=new AtomicBoolean();
   FutureTask<Process> launch=new FutureTask<>(()->{Process child=new ProcessBuilder(argv).start();spawned.set(child);if(abandoned.get())child.destroyForcibly();return child;});
   Thread launcher=new Thread(launch,"root-spawn");launcher.setDaemon(true);launcher.start();
   try{while(!launch.isDone()){if(cancel.cancelled||System.nanoTime()>=deadline)throw new TimeoutException("spawn deadline/cancel");Thread.sleep(5);}p=launch.get();}
   catch(ExecutionException e){r.category="spawn";r.error=e.getCause().toString();return r;}
   finally{if(p==null){abandoned.set(true);Process child=spawned.get();if(child!=null)child.destroyForcibly();launch.cancel(true);}}

   p.getOutputStream().close();out=readers.submit(new Drain(p.getInputStream(),overflow));err=readers.submit(new Drain(p.getErrorStream(),overflow));
   while(!p.waitFor(10,TimeUnit.MILLISECONDS)){if(overflow.get())throw new IllegalArgumentException("output limit");if(cancel.cancelled||System.nanoTime()>=deadline)throw new TimeoutException("cancelled/deadline");}
   r.exit=p.exitValue();
   r.stdout=out.get(Math.max(1,deadline-System.nanoTime()),TimeUnit.NANOSECONDS);r.stderr=err.get(Math.max(1,deadline-System.nanoTime()),TimeUnit.NANOSECONDS);
   if(overflow.get())throw new IllegalArgumentException("output limit");
   if(cancel.cancelled||System.nanoTime()>=deadline)throw new TimeoutException("completion deadline/cancel");
   if(r.exit!=0){r.category="denied";r.error="nonzero exit";}
  } catch(TimeoutException e){r.category="timeout";r.error=e.toString();}
    catch(InterruptedException e){Thread.currentThread().interrupt();r.category="timeout";r.error="interrupted";}
    catch(Exception e){r.category="protocol";r.error=e.toString();}
  finally {if(p!=null){p.destroy();if(p.isAlive())p.destroyForcibly();try{p.getInputStream().close();p.getErrorStream().close();}catch(IOException ignored){}}if(out!=null&&out.isDone())try{r.stdout=out.get();}catch(Exception ignored){}if(err!=null&&err.isDone())try{r.stderr=err.get();}catch(Exception ignored){}readers.shutdownNow();}
  return r;
 }
 public static Result command(boolean pathDiagnostic,boolean status,long deadline,Cancel c){return execute(new String[]{pathDiagnostic?"su":"/system/bin/su","-c",status?STATUS:"id"},deadline,c);}
 public static Result probeModules(long deadline,Cancel c){return execute(new String[]{"/system/bin/su","-c",MODULE_PROBE},deadline,c);}
 public static void requireRoot(Result r){if(!"ok".equals(r.category)||r.exit==null||r.exit!=0||!r.stderr.trim().isEmpty()||!r.stdout.trim().matches("uid=0\\(root\\)(?:\\s+.*)?")){if(r.category.equals("ok"))r.category="protocol";throw new IllegalArgumentException("root id requires exit=0 and uid=0(root)");}}
}
