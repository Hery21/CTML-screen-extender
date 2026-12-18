// Ghidra headless post-script: decompile every function whose name contains one of the given
// substrings and write the C to a file. Args: OUTPUT_FILE SUBSTRING [SUBSTRING ...]
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import java.io.*;
public class DumpFns extends GhidraScript {
  public void run() throws Exception {
    String[] args = getScriptArgs();
    String out = args[0];
    DecompInterface di = new DecompInterface(); di.openProgram(currentProgram);
    PrintWriter pw = new PrintWriter(new FileWriter(out));
    for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
      String n = f.getName(true);
      boolean want=false;
      for (int i=1;i<args.length;i++) if (n.contains(args[i])) want=true;
      if (!want) continue;
      DecompileResults r = di.decompileFunction(f, 120, monitor);
      pw.println("// ===== " + n + " @ " + f.getEntryPoint());
      pw.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// FAILED " + r.getErrorMessage());
    }
    pw.close();
  }
}
