package managerintegration;
import java.util.concurrent.TimeUnit;
/** Real host subprocess fixtures, never Android root evidence. */
public class RootClientTest {
 static int cases;
 static RootClient.Result fixture(String mode,long ms){return RootClient.execute(new String[]{System.getProperty("java.home")+"/bin/java","-cp",System.getProperty("java.class.path"),"managerintegration.RootClientTest","child",mode},System.nanoTime()+TimeUnit.MILLISECONDS.toNanos(ms),new RootClient.Cancel());}
 static void need(boolean b){if(!b)throw new AssertionError();cases++;}
 public static void main(String[] args)throws Exception{
  if(args.length>0){switch(args[1]){case "stdout":for(int i=0;i<100000;i++)System.out.print('a');break;case "stderr":for(int i=0;i<100000;i++)System.err.print('a');break;case "timeout":Thread.sleep(10000);break;case "denied":System.err.print("permission denied");System.exit(1);break;case "fakeuid":System.out.println("uid=1000(shell) gid=1000(shell)");break;case "root":System.out.println("uid=0(root) gid=0(root)");break;case "drift":System.out.println("{\"protocol\":2}");break;}return;}
  for(String m:new String[]{"stdout","stderr"}){RootClient.Result r=fixture(m,2000);need(r.category.equals("protocol"));need(r.stdout.length()<=8192&&r.stderr.length()<=8192);}
  need(fixture("timeout",150).category.equals("timeout"));need(fixture("denied",2000).category.equals("denied"));
  try{RootClient.requireRoot(fixture("fakeuid",2000));throw new AssertionError();}catch(IllegalArgumentException expected){cases++;}
  RootClient.requireRoot(fixture("root",2000));cases++;
  try{Protocol.validate(Protocol.parse(fixture("drift",2000).stdout),ProtocolTest.boot);throw new AssertionError();}catch(IllegalArgumentException expected){cases++;}
  RootClient.Cancel c=new RootClient.Cancel();c.cancel();need(RootClient.execute(new String[]{"/not-executed"},System.nanoTime()+100000000,c).category.equals("timeout"));need(RootClient.execute(new String[]{"/no-such-root-client-fixture"},System.nanoTime()+1000000000,new RootClient.Cancel()).category.equals("spawn"));
  Protocol.Session old=new Protocol.Session();old.fail();try{old.observe(Protocol.parse(ProtocolTest.base),ProtocolTest.boot);throw new AssertionError();}catch(IllegalArgumentException expected){cases++;}
  Protocol.Session fresh=new Protocol.Session();fresh.observe(Protocol.parse(ProtocolTest.base),ProtocolTest.boot);need(old.stopped&&!fresh.stopped);
  java.util.Map<String,Object> changed=Protocol.parse(ProtocolTest.base);changed.put("digest",ProtocolTest.repeat("b",64));try{fresh.observe(changed,ProtocolTest.boot);throw new AssertionError();}catch(IllegalArgumentException expected){need(fresh.stopped);}
  System.out.println("PASS "+cases+" actual hostProcess fixtures; NOT device execution or UI acceptance");
 }
}
