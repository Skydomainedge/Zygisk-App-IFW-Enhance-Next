package migration;
import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.util.*;
/** Pure strict decoder: no device writes, shell, IFW, preferences, or implicit user selection. */
public final class StrictBackup {
 public static final int MAX_BYTES=8388608, MAX_ENTRIES=20000, MAX_DEPTH=8, MAX_STRING=4096;
 public static final class Entry {
  public final String component; public final boolean status;
  Entry(String c,boolean s){component=c;status=s;}
 }
 public static final class Plan {
  public final Map<String,String> settings; public final List<Entry> entries;
  public final int userId; public final boolean blacklist,directShare;
  Plan(Map<String,String>s,List<Entry>e,int u){settings=Collections.unmodifiableMap(new LinkedHashMap<>(s));entries=Collections.unmodifiableList(new ArrayList<>(e));userId=u;blacklist=!"false".equals(s.get("pref_blacklist"));directShare="true".equals(s.get("pref_direct_share"));}
  /** n5/b.d: stored status == pref_blacklist(default true). */
  public boolean selectedForLegacyBlock(Entry e){return e.status==blacklist;}
  /** V1 cannot carry preferences, user or DirectShare; never claim lossless applicability. */
  public boolean canApplyControlV1(){return false;}
 }
 private static IllegalArgumentException bad(){return new IllegalArgumentException("INVALID_BACKUP");}
 public static Plan read(InputStream in,int user) throws IOException {
  if(user<0)throw bad();ByteArrayOutputStream b=new ByteArrayOutputStream();byte[] buf=new byte[8192];int n;
  while((n=in.read(buf))!=-1){if(b.size()+n>MAX_BYTES)throw bad();b.write(buf,0,n);}return decode(b.toByteArray(),user);
 }
 public static Plan decode(byte[] bytes,int user){
  if(bytes.length>MAX_BYTES||user<0)throw bad();String text;
  try{text=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes)).toString();}catch(CharacterCodingException ex){throw bad();}
  Parser p=new Parser(text);Map<?,?> r=map(p.value(0));p.ws();if(p.i!=text.length()||!keys(r,"settings","components"))throw bad();
  Map<?,?> raw=map(r.get("settings"));if(raw.size()>256)throw bad();Map<String,String>s=new LinkedHashMap<>();
  for(Map.Entry<?,?>e:raw.entrySet()){if(!(e.getValue() instanceof String)||!((String)e.getKey()).matches("[A-Za-z0-9_.-]{1,128}"))throw bad();s.put((String)e.getKey(),(String)e.getValue());}
  for(String k:Arrays.asList("pref_blacklist","pref_system_app","pref_direct_share"))if(s.containsKey(k)&&!s.get(k).equals("true")&&!s.get(k).equals("false"))throw bad();
  if(!(r.get("components") instanceof List))throw bad();List<?> rows=(List<?>)r.get("components");if(rows.size()>MAX_ENTRIES)throw bad();List<Entry> entries=new ArrayList<>();Set<String>seen=new HashSet<>();
  for(Object row:rows){Map<?,?>e=map(row);if(!keys(e,"component","status")||!(e.get("component") instanceof String)||!(e.get("status") instanceof Boolean))throw bad();String c=(String)e.get("component");
   if(!c.matches("[A-Za-z0-9_]{1,64}/[A-Za-z_][A-Za-z0-9_]*(?:\\.[A-Za-z_][A-Za-z0-9_]*)+/\\.?[A-Za-z_$][A-Za-z0-9_$]*(?:\\.[A-Za-z_$][A-Za-z0-9_$]*)*")||!seen.add(c))throw bad();entries.add(new Entry(c,(Boolean)e.get("status")));}
  return new Plan(s,entries,user);
 }
 private static boolean keys(Map<?,?>m,String a,String b){return m.size()==2&&m.containsKey(a)&&m.containsKey(b);}
 private static Map<?,?>map(Object o){if(!(o instanceof Map))throw bad();return (Map<?,?>)o;}
 private static final class Parser {
  final String s;int i,nodes;Parser(String s){this.s=s;}
  void ws(){while(i<s.length()&&" \t\r\n".indexOf(s.charAt(i))>=0)i++;}
  char next(){if(i>=s.length())throw bad();return s.charAt(i++);}
  Object value(int d){ws();if(d>MAX_DEPTH||++nodes>MAX_ENTRIES*6+1024||i>=s.length())throw bad();char c=s.charAt(i);
   if(c=='"')return string();
   if(c=='{'){i++;Map<String,Object>m=new LinkedHashMap<>();ws();if(i<s.length()&&s.charAt(i)=='}'){i++;return m;}while(true){ws();String k=string();ws();if(next()!=':')throw bad();Object v=value(d+1);if(m.containsKey(k))throw bad();m.put(k,v);ws();c=next();if(c=='}')return m;if(c!=',')throw bad();}}
   if(c=='['){i++;List<Object>a=new ArrayList<>();ws();if(i<s.length()&&s.charAt(i)==']'){i++;return a;}while(true){if(a.size()>=MAX_ENTRIES)throw bad();a.add(value(d+1));ws();c=next();if(c==']')return a;if(c!=',')throw bad();}}
   if(s.startsWith("true",i)){i+=4;return Boolean.TRUE;}if(s.startsWith("false",i)){i+=5;return Boolean.FALSE;}throw bad();
  }
  String string(){if(next()!='"')throw bad();StringBuilder b=new StringBuilder();while(true){char c=next();if(c=='"')break;if(c<32)throw bad();if(c=='\\'){c=next();switch(c){case '"':case '\\':case '/':break;case 'b':c='\b';break;case 'f':c='\f';break;case 'n':c='\n';break;case 'r':c='\r';break;case 't':c='\t';break;case 'u':int x=0;for(int j=0;j<4;j++){int h="0123456789abcdef".indexOf(Character.toLowerCase(next()));if(h<0)throw bad();x=x*16+h;}c=(char)x;break;default:throw bad();}}b.append(c);if(b.length()>MAX_STRING)throw bad();}
   String v=b.toString();for(int j=0;j<v.length();j++){char c=v.charAt(j);if(Character.isHighSurrogate(c)){if(++j>=v.length()||!Character.isLowSurrogate(v.charAt(j)))throw bad();}else if(Character.isLowSurrogate(c)||Character.isISOControl(c)||(c>=0x202a&&c<=0x202e)||(c>=0x2066&&c<=0x2069)||c==0xfeff)throw bad();}return v;
  }
 }
}
