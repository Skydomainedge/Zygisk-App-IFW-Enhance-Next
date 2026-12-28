package managerintegration;
import java.math.BigInteger;
import java.util.*;
/** Pure validator shared by APK and actual JVM negative tests. No backend writes. */
public final class Protocol {
 public static final String VERIFY="INPUT_STATE_HASH_SCHEMA_POLICY_AND_CURRENT_BOOT_ONLY_NOT_ATTESTATION";
 public static final String CAPABILITY="THIS_EXECUTABLE_ONLY_NOT_SYSTEM_GLOBAL";
 private static final String[] FIELDS={"protocol","guard_verified","verification_scope","state","reason","pending","pending_count","boot_id","generation","digest","history_count","persisted_policy","production_writes","hook_active","table_writes","capability_scope","trusted_observation_digest"};
 private static void need(boolean b,String why){if(!b)throw new IllegalArgumentException(why);}
 private static String text(Map<String,Object> m,String k){Object v=m.get(k);need(v instanceof String,"string "+k);return (String)v;}
 private static boolean bool(Map<String,Object> m,String k){Object v=m.get(k);need(v instanceof Boolean,"boolean "+k);return (Boolean)v;}
 private static BigInteger number(Map<String,Object> m,String k){Object v=m.get(k);need(v instanceof Byte||v instanceof Short||v instanceof Integer||v instanceof Long||v instanceof BigInteger,"integer "+k);String n=v.toString();need(n.matches("0|[1-9][0-9]*"),"unsigned "+k);BigInteger b=new BigInteger(n);need(b.bitLength()<=64,"overflow "+k);return b;}
 public static Map<String,Object> parse(String raw){
  Map<String,Object> m=new LinkedHashMap<String,Object>();
  java.util.regex.Pattern token=java.util.regex.Pattern.compile("\\s*\\\"([a-z_]+)\\\"\\s*:\\s*(\\\"[A-Za-z0-9_-]*\\\"|true|false|0|[1-9][0-9]*)\\s*");
  String s=raw.trim();need(s.startsWith("{")&&s.endsWith("}"),"JSON object");int i=1,end=s.length()-1;
  while(i<end){java.util.regex.Matcher t=token.matcher(s);t.region(i,end);need(t.lookingAt(),"JSON token");String k=t.group(1),v=t.group(2);need(!m.containsKey(k),"duplicate key");Object o=v.startsWith("\"")?v.substring(1,v.length()-1):v.equals("true")?Boolean.TRUE:v.equals("false")?Boolean.FALSE:new BigInteger(v);m.put(k,o);i=t.end();if(i==end)break;need(s.charAt(i)==',',"JSON separator");i++;need(i<end,"JSON trailing comma");}
  return m;
 }
 public static String validate(Map<String,Object> m,String boot){
  need(m.size()==FIELDS.length,"field count");for(String f:FIELDS)need(m.containsKey(f),"missing "+f);
  need(number(m,"protocol").equals(BigInteger.ONE),"protocol");
  need(bool(m,"guard_verified"),"unverified");
  need(VERIFY.equals(text(m,"verification_scope")),"verification scope");
  need(CAPABILITY.equals(text(m,"capability_scope")),"capability scope");
  need(!bool(m,"production_writes")&&!bool(m,"hook_active")&&!bool(m,"table_writes"),"executable writes/hook");
  need("PRODUCTION_BLOCKED".equals(text(m,"persisted_policy")),"persisted policy");
  String state=text(m,"state");boolean safe=state.equals("READ_ONLY_SAFE");need(safe||state.equals("READ_ONLY_PRODUCTION_BLOCKED"),"state");
  String b=text(m,"boot_id");need(b.matches("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")&&b.equals(boot),"boot mismatch");
  need(text(m,"digest").matches("[0-9a-f]{64}"),"digest");
  BigInteger gen=number(m,"generation"),history=number(m,"history_count"),count=number(m,"pending_count");
  need(history.signum()>0&&history.compareTo(BigInteger.valueOf(128))<=0,"history range");
  need(gen.compareTo(history)>=0&&count.compareTo(history)<=0,"generation/count");
  boolean pending=bool(m,"pending");need(pending==(count.signum()>0),"pending/count");
  need(safe?count.compareTo(BigInteger.valueOf(3))>=0:count.compareTo(BigInteger.valueOf(3))<0,"safe/count");
  String reason=text(m,"reason"),evidence=text(m,"trusted_observation_digest");
  if(safe)need(reason.equals("TWO_PREVIOUS_BOOTS_PENDING_NOT_CLEARED")&&pending&&evidence.isEmpty(),"safe reason/evidence");
  else if(!pending)need(reason.equals("EXPLICIT_TRUSTED_OBSERVATION_ASSERTION_NOT_SYSTEM_PROOF")&&evidence.matches("[0-9a-f]{64}"),"stable reason/evidence");
  else need((reason.equals("EXPLICIT_INITIALIZATION_NO_PRIOR_HISTORY")||reason.equals("NEW_BOOT_PENDING_TRUSTED_OBSERVATION")||(reason.equals("OPERATOR_CONFIRMED_RESET_PENDING_OBSERVATION")&&count.equals(BigInteger.ONE)))&&evidence.isEmpty(),"pending reason/evidence");
  if(reason.equals("EXPLICIT_INITIALIZATION_NO_PRIOR_HISTORY"))need(history.equals(BigInteger.ONE)&&gen.equals(BigInteger.ONE)&&count.equals(BigInteger.ONE),"init counters");
  StringBuilder fingerprint=new StringBuilder();for(String f:FIELDS)fingerprint.append(f).append('=').append(m.get(f)).append('\n');return fingerprint.toString();
 }
 public static final class Session {
  private String baseline;public boolean stopped;
  public synchronized void observe(Map<String,Object> m,String boot){
   need(!stopped,"STOPPED");try{String f=validate(m,boot);if(baseline!=null)need(baseline.equals(f),"guard snapshot changed (generation/digest/fields)");baseline=f;}catch(RuntimeException e){stopped=true;throw e;}
  }
  public synchronized void fail(){stopped=true;}
 }
 public enum GuardLayer { STABLE, PENDING, SAFE_LATCHED, UNREACHABLE, PROTOCOL_ERROR }
 public enum ModuleVariant { PRODUCTION_GUARD_ENFORCED, GUARD_DISABLED_TEST_ONLY_BYPASS, NONE, CONFLICTING, UNKNOWN_ERROR }
 public enum NativePmsLayer { ACTIVE_HANDSHAKE_VERIFIED, INACTIVE_NOT_FILTERED, PROBE_ERROR_NO_SELF_DECLARATION, PROBE_ERROR_EXCEPTION }
 public enum OverallStatus { ACTIVE_GUARD_PROTECTED, ACTIVE_BYPASS_TEST_ONLY_WARNING, INACTIVE_GUARD_SAFE_LATCHED, INACTIVE_PMS_NOT_HOOKED, ERROR_FAIL_CLOSED }
 public static final class ModuleProbe {
  public final ModuleVariant variant; public final int ifwXmlCount; public final String detail;
  public ModuleProbe(ModuleVariant v,int count,String d){variant=v;ifwXmlCount=count;detail=d;}
 }
 public static final class ActivationReport {
  public final GuardLayer guardLayer;
  public final String guardDetail;
  public final ModuleVariant moduleVariant;
  public final NativePmsLayer nativePmsLayer;
  public final String pmsDetail;
  public final int ifwXmlCount;
  public final OverallStatus overall;
  public final boolean guardReachable;
  public final boolean nativePmsActive;
  public final boolean bypassWarning;
  public final boolean releaseEligible;
  ActivationReport(GuardLayer gl,String gd,ModuleVariant mv,NativePmsLayer np,String pd,int xml,OverallStatus ov,boolean gr,boolean npa,boolean bw,boolean re){
   guardLayer=gl;guardDetail=gd;moduleVariant=mv;nativePmsLayer=np;pmsDetail=pd;ifwXmlCount=xml;overall=ov;guardReachable=gr;nativePmsActive=npa;bypassWarning=bw;releaseEligible=re;
  }
  public String formatSummary(){
   StringBuilder sb=new StringBuilder();
   if(bypassWarning){sb.append("[WARNING: GUARD_DISABLED_TEST_ONLY BYPASS MODE - NOT RELEASE ELIGIBLE]\n");}
   sb.append("Overall: ").append(overall).append('\n');
   sb.append("1) Boot Guard (CLI scope only): ").append(guardLayer).append(" [reachable=").append(guardReachable).append("] ").append(guardDetail).append('\n');
   sb.append("2) Module Variant: ").append(moduleVariant).append(" [bypass_warning=").append(bypassWarning).append("]\n");
   sb.append("3) Native/PMS Handshake: ").append(nativePmsLayer).append(" [active=").append(nativePmsActive).append("] ").append(pmsDetail).append('\n');
   sb.append("4) IFW Rule Files (/data/system/ifw/*.xml): ").append(ifwXmlCount).append('\n');
   sb.append("Release Eligible: ").append(releaseEligible);
   return sb.toString();
  }
 }
 public static GuardLayer classifyGuard(Map<String,Object> validated){
  need(validated!=null,"null guard map");
  String state=text(validated,"state");
  if("READ_ONLY_SAFE".equals(state))return GuardLayer.SAFE_LATCHED;
  return bool(validated,"pending")?GuardLayer.PENDING:GuardLayer.STABLE;
 }
 public static ModuleProbe parseModuleProbe(String raw){
  if(raw==null||raw.trim().isEmpty())return new ModuleProbe(ModuleVariant.UNKNOWN_ERROR,-1,"EMPTY_PROBE");
  int prod=-1,bypass=-1,xml=-1;
  for(String line:raw.split("\n")){
   String t=line.trim();if(t.isEmpty())continue;
   String[] kv=t.split("=",2);if(kv.length!=2)return new ModuleProbe(ModuleVariant.UNKNOWN_ERROR,-1,"MALFORMED_LINE:"+t);
   try{
    int v=Integer.parseInt(kv[1].trim());
    if("prod_enabled".equals(kv[0].trim())&&(v==0||v==1))prod=v;
    else if("bypass_enabled".equals(kv[0].trim())&&(v==0||v==1))bypass=v;
    else if("ifw_xml_count".equals(kv[0].trim())&&v>=0)xml=v;
    else return new ModuleProbe(ModuleVariant.UNKNOWN_ERROR,-1,"UNEXPECTED_KV:"+t);
   }catch(NumberFormatException e){return new ModuleProbe(ModuleVariant.UNKNOWN_ERROR,-1,"BAD_INT:"+t);}
  }
  if(prod<0||bypass<0||xml<0)return new ModuleProbe(ModuleVariant.UNKNOWN_ERROR,-1,"INCOMPLETE_FIELDS");
  if(prod==1&&bypass==1)return new ModuleProbe(ModuleVariant.CONFLICTING,xml,"BOTH_PROD_AND_BYPASS_ENABLED");
  if(prod==1)return new ModuleProbe(ModuleVariant.PRODUCTION_GUARD_ENFORCED,xml,"intent_startup_observer");
  if(bypass==1)return new ModuleProbe(ModuleVariant.GUARD_DISABLED_TEST_ONLY_BYPASS,xml,"intent_guard_disabled_scenario_test");
  return new ModuleProbe(ModuleVariant.NONE,xml,"NO_ENABLED_MODULE");
 }
 /** Strictly separates Guard CLI reachability/stability, module variant/bypass warning, and live PMS handshake. */
 public static ActivationReport evaluate(GuardLayer gl,String gd,ModuleVariant mv,NativePmsLayer np,String pd,int ifwXmlCount){
  boolean guardReachable=(gl==GuardLayer.STABLE||gl==GuardLayer.PENDING||gl==GuardLayer.SAFE_LATCHED);
  boolean pmsActive=(np==NativePmsLayer.ACTIVE_HANDSHAKE_VERIFIED);
  boolean bypassWarn=(mv==ModuleVariant.GUARD_DISABLED_TEST_ONLY_BYPASS);
  if(np==NativePmsLayer.PROBE_ERROR_EXCEPTION||np==NativePmsLayer.PROBE_ERROR_NO_SELF_DECLARATION||mv==ModuleVariant.CONFLICTING||mv==ModuleVariant.UNKNOWN_ERROR||gl==GuardLayer.PROTOCOL_ERROR){
   return new ActivationReport(gl,gd,mv,np,pd,ifwXmlCount,OverallStatus.ERROR_FAIL_CLOSED,guardReachable,false,bypassWarn,false);
  }
  if(mv==ModuleVariant.GUARD_DISABLED_TEST_ONLY_BYPASS){
   OverallStatus ov=pmsActive?OverallStatus.ACTIVE_BYPASS_TEST_ONLY_WARNING:OverallStatus.INACTIVE_PMS_NOT_HOOKED;
   return new ActivationReport(gl,gd,mv,np,pd,ifwXmlCount,ov,guardReachable,pmsActive,true,false);
  }
  if(gl==GuardLayer.SAFE_LATCHED){
   // Fail-closed invariant: when Guard is SAFE-latched and prod module is used, PMS MUST NOT be active.
   OverallStatus ov=pmsActive?OverallStatus.ERROR_FAIL_CLOSED:OverallStatus.INACTIVE_GUARD_SAFE_LATCHED;
   return new ActivationReport(gl,gd,mv,np,pd,ifwXmlCount,ov,true,pmsActive,false,false);
  }
  if(!pmsActive){
   return new ActivationReport(gl,gd,mv,np,pd,ifwXmlCount,OverallStatus.INACTIVE_PMS_NOT_HOOKED,guardReachable,false,false,false);
  }
  if(mv==ModuleVariant.PRODUCTION_GUARD_ENFORCED&&(gl==GuardLayer.STABLE||gl==GuardLayer.PENDING)){
   return new ActivationReport(gl,gd,mv,np,pd,ifwXmlCount,OverallStatus.ACTIVE_GUARD_PROTECTED,true,true,false,false);
  }
  return new ActivationReport(gl,gd,mv,np,pd,ifwXmlCount,OverallStatus.ERROR_FAIL_CLOSED,guardReachable,pmsActive,bypassWarn,false);
 }
}
