// Original test, ISC; Android API jar is used only as a type provider, no Android calls.
import com.github.kr328.zloader.internal.Loader;
public final class TestLoader {
 public static void main(String[] args) throws Exception {
  var f=Loader.class.getDeclaredField("isBinderInterceptorAvailable");f.setAccessible(true);
  f.setBoolean(null,false);
  try {Loader.unregisterRedirectBinder(null);throw new AssertionError();}catch(IllegalStateException expected){}
  try {Loader.callExecTransact(null,0,null,null,0);throw new AssertionError();}catch(IllegalStateException expected){}
  f.setBoolean(null,true);
  if(Loader.unregisterRedirectBinder(null))throw new AssertionError();
  try {Loader.callExecTransact(null,0,null,null,0);throw new AssertionError();}catch(UnsatisfiedLinkError expected){}
  System.out.println("PASS Loader availability guards: disabled throws; enabled unregister works and native dispatch reached (no JNI library loaded)");
 }
}
