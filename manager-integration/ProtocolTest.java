package managerintegration;
import java.util.*;import java.nio.file.*;import java.math.BigInteger;
public class ProtocolTest {
 static int cases;static String boot="11111111-1111-4111-8111-111111111111";
 static String base="{\"protocol\":1,\"guard_verified\":true,\"verification_scope\":\"INPUT_STATE_HASH_SCHEMA_POLICY_AND_CURRENT_BOOT_ONLY_NOT_ATTESTATION\",\"state\":\"READ_ONLY_PRODUCTION_BLOCKED\",\"reason\":\"EXPLICIT_INITIALIZATION_NO_PRIOR_HISTORY\",\"pending\":true,\"pending_count\":1,\"boot_id\":\""+boot+"\",\"generation\":1,\"digest\":\""+repeat("a",64)+"\",\"history_count\":1,\"persisted_policy\":\"PRODUCTION_BLOCKED\",\"production_writes\":false,\"hook_active\":false,\"table_writes\":false,\"capability_scope\":\"THIS_EXECUTABLE_ONLY_NOT_SYSTEM_GLOBAL\",\"trusted_observation_digest\":\"\"}";
 static String repeat(String s,int n){StringBuilder b=new StringBuilder();while(n-->0)b.append(s);return b.toString();}
 static void bad(String k,Object v){Map<String,Object> m=Protocol.parse(base);m.put(k,v);Protocol.Session s=new Protocol.Session();try{s.observe(m,boot);throw new AssertionError("accepted "+k+"="+v);}catch(IllegalArgumentException ok){if(!s.stopped)throw new AssertionError("not latched");cases++;}}
 static void rawbad(String r){try{Protocol.validate(Protocol.parse(r),boot);throw new AssertionError("accepted malformed");}catch(IllegalArgumentException e){cases++;}}
 public static void main(String[]args)throws Exception {
  Protocol.Session session=new Protocol.Session();session.observe(Protocol.parse(base),boot);session.observe(Protocol.parse(base),boot);cases+=2;
  for(String k:new String[]{"protocol","pending_count","generation","history_count"}){bad(k,"1");bad(k,1.0);bad(k,BigInteger.valueOf(-1));}
  bad("protocol",2);bad("generation",BigInteger.ZERO);bad("generation",BigInteger.ONE.shiftLeft(64));bad("history_count",129);bad("pending_count",2);bad("pending",false);
  bad("state","ACTIVE");bad("guard_verified",false);bad("guard_verified","true");bad("boot_id","22222222-2222-4222-8222-222222222222");bad("digest","a");bad("digest",repeat("A",64));bad("verification_scope","SYSTEM_GLOBAL");bad("capability_scope","SYSTEM_GLOBAL");bad("persisted_policy","ACTIVE");
  for(String k:new String[]{"production_writes","hook_active","table_writes"}){bad(k,true);bad(k,"false");}
  bad("reason","FIXTURE");bad("trusted_observation_digest",repeat("a",64));
  for(String k:Protocol.parse(base).keySet()){Map<String,Object> m=Protocol.parse(base);m.remove(k);try{Protocol.validate(m,boot);throw new AssertionError("missing accepted");}catch(IllegalArgumentException e){cases++;}}
  rawbad(base.replace("\"protocol\":1","\"protocol\":1,\"protocol\":1"));rawbad(base+"x");rawbad(base.substring(0,base.length()-1)+",}");rawbad(base.replace("\"protocol\":1","\"protocol\":1.0"));
  Map<String,Object> safe=Protocol.parse(base);safe.put("state","READ_ONLY_SAFE");safe.put("reason","TWO_PREVIOUS_BOOTS_PENDING_NOT_CLEARED");safe.put("pending_count",3);safe.put("history_count",3);safe.put("generation",3);Protocol.validate(safe,boot);cases++;
  for(String k:new String[]{"generation","digest"}){Protocol.Session s=new Protocol.Session();s.observe(Protocol.parse(base),boot);Map<String,Object> changed=Protocol.parse(base);changed.put(k,k.equals("digest")?repeat("b",64):2);try{s.observe(changed,boot);throw new AssertionError("drift accepted");}catch(IllegalArgumentException e){if(!s.stopped)throw new AssertionError();cases++;}try{s.observe(Protocol.parse(base),boot);throw new AssertionError("unlatched");}catch(IllegalArgumentException e){cases++;}}
  // Independently retained real C-host CLI stdout samples, never treated as Android observations.
  for(String file:args){String r=new String(Files.readAllBytes(Paths.get(file)),"UTF-8");Map<String,Object> m=Protocol.parse(r);Protocol.validate(m,(String)m.get("boot_id"));cases++;}
  // Separated Guard / Module / Native PMS activation protocol tests
  Map<String,Object> stableMap=Protocol.parse(base);stableMap.put("pending",false);stableMap.put("pending_count",0);stableMap.put("reason","EXPLICIT_TRUSTED_OBSERVATION_ASSERTION_NOT_SYSTEM_PROOF");stableMap.put("trusted_observation_digest",repeat("c",64));
  Protocol.validate(stableMap,boot);
  if(Protocol.classifyGuard(stableMap)!=Protocol.GuardLayer.STABLE)throw new AssertionError("expected STABLE");cases++;
  if(Protocol.classifyGuard(safe)!=Protocol.GuardLayer.SAFE_LATCHED)throw new AssertionError("expected SAFE_LATCHED");cases++;
  Protocol.ModuleProbe mpProd=Protocol.parseModuleProbe("prod_enabled=1\nbypass_enabled=0\nifw_xml_count=5\n");
  if(mpProd.variant!=Protocol.ModuleVariant.PRODUCTION_GUARD_ENFORCED||mpProd.ifwXmlCount!=5)throw new AssertionError("prod probe");cases++;
  Protocol.ModuleProbe mpBypass=Protocol.parseModuleProbe("prod_enabled=0\nbypass_enabled=1\nifw_xml_count=5\n");
  if(mpBypass.variant!=Protocol.ModuleVariant.GUARD_DISABLED_TEST_ONLY_BYPASS)throw new AssertionError("bypass probe");cases++;
  Protocol.ModuleProbe mpConflict=Protocol.parseModuleProbe("prod_enabled=1\nbypass_enabled=1\nifw_xml_count=5\n");
  if(mpConflict.variant!=Protocol.ModuleVariant.CONFLICTING)throw new AssertionError("conflict probe");cases++;
  Protocol.ModuleProbe mpBad=Protocol.parseModuleProbe("garbage");
  if(mpBad.variant!=Protocol.ModuleVariant.UNKNOWN_ERROR)throw new AssertionError("bad probe");cases++;
  // 1) Guard STABLE (even with CLI hook_active=false) + prod module + PMS handshake active => ACTIVE_GUARD_PROTECTED
  Protocol.ActivationReport rActive=Protocol.evaluate(Protocol.GuardLayer.STABLE,"ok",mpProd.variant,Protocol.NativePmsLayer.ACTIVE_HANDSHAKE_VERIFIED,"empty",5);
  if(rActive.overall!=Protocol.OverallStatus.ACTIVE_GUARD_PROTECTED||!rActive.guardReachable||!rActive.nativePmsActive||rActive.bypassWarning)throw new AssertionError("active prod");cases++;
  // 2) Guard UNREACHABLE + bypass module + PMS handshake active => ACTIVE_BYPASS_TEST_ONLY_WARNING with bypassWarning=true, releaseEligible=false
  Protocol.ActivationReport rBypass=Protocol.evaluate(Protocol.GuardLayer.UNREACHABLE,"missing",mpBypass.variant,Protocol.NativePmsLayer.ACTIVE_HANDSHAKE_VERIFIED,"empty",5);
  if(rBypass.overall!=Protocol.OverallStatus.ACTIVE_BYPASS_TEST_ONLY_WARNING||rBypass.guardReachable||!rBypass.nativePmsActive||!rBypass.bypassWarning||rBypass.releaseEligible||!rBypass.formatSummary().contains("WARNING: GUARD_DISABLED_TEST_ONLY"))throw new AssertionError("bypass warning");cases++;
  // 3) Guard SAFE_LATCHED + prod module + PMS inactive => INACTIVE_GUARD_SAFE_LATCHED (expected fail-closed)
  Protocol.ActivationReport rSafe=Protocol.evaluate(Protocol.GuardLayer.SAFE_LATCHED,"safe",mpProd.variant,Protocol.NativePmsLayer.INACTIVE_NOT_FILTERED,"count=1",5);
  if(rSafe.overall!=Protocol.OverallStatus.INACTIVE_GUARD_SAFE_LATCHED||rSafe.nativePmsActive||rSafe.bypassWarning)throw new AssertionError("safe inactive");cases++;
  // 4) Guard SAFE_LATCHED + prod module + PMS unexpectedly active => ERROR_FAIL_CLOSED (safety invariant violation)
  Protocol.ActivationReport rSafeAnomaly=Protocol.evaluate(Protocol.GuardLayer.SAFE_LATCHED,"safe",mpProd.variant,Protocol.NativePmsLayer.ACTIVE_HANDSHAKE_VERIFIED,"empty",5);
  if(rSafeAnomaly.overall!=Protocol.OverallStatus.ERROR_FAIL_CLOSED)throw new AssertionError("safe anomaly");cases++;
  // 5) Guard STABLE + prod module + PMS inactive => INACTIVE_PMS_NOT_HOOKED (never fakes active!)
  Protocol.ActivationReport rInactive=Protocol.evaluate(Protocol.GuardLayer.STABLE,"ok",mpProd.variant,Protocol.NativePmsLayer.INACTIVE_NOT_FILTERED,"count=1",5);
  if(rInactive.overall!=Protocol.OverallStatus.INACTIVE_PMS_NOT_HOOKED||rInactive.nativePmsActive)throw new AssertionError("pms inactive");cases++;
  // 6) PMS probe exception => ERROR_FAIL_CLOSED (never swallows exception!)
  Protocol.ActivationReport rErr=Protocol.evaluate(Protocol.GuardLayer.STABLE,"ok",mpProd.variant,Protocol.NativePmsLayer.PROBE_ERROR_EXCEPTION,"RemoteException",5);
  if(rErr.overall!=Protocol.OverallStatus.ERROR_FAIL_CLOSED||rErr.nativePmsActive)throw new AssertionError("pms exception");cases++;
  // 7) Conflicting modules => ERROR_FAIL_CLOSED
  Protocol.ActivationReport rConf=Protocol.evaluate(Protocol.GuardLayer.STABLE,"ok",mpConflict.variant,Protocol.NativePmsLayer.ACTIVE_HANDSHAKE_VERIFIED,"empty",5);
  if(rConf.overall!=Protocol.OverallStatus.ERROR_FAIL_CLOSED)throw new AssertionError("conflict fail closed");cases++;
  System.out.println("PASS "+cases+" protocol checks (strict 17-field parser, types/ranges/scopes, SAFE, unchanged snapshot, STOP latch, separated Guard/Module/PMS status & bypass warning, C-host output samples); NOT Android runtime acceptance");
 }
}
