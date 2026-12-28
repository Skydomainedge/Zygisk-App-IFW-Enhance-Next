import migration.StrictBackup;
public final class HostTest {
 public static void main(String[] args) throws Exception {
  byte[] b=System.in.readAllBytes();
  try{StrictBackup.Plan p=StrictBackup.decode(b,10);int selected=0;for(StrictBackup.Entry e:p.entries)if(p.selectedForLegacyBlock(e))selected++;
   System.out.println("OK "+p.entries.size()+" "+p.settings.size()+" "+selected+" "+p.userId+" "+p.directShare);
  }catch(IllegalArgumentException e){System.out.println("REJECT");System.exit(2);}
 }
}
