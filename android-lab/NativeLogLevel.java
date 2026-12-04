import com.sun.jdi.*;
import com.sun.jdi.connect.*;
import java.nio.file.*;
import java.util.*;

/** Disables only periodic instrumentation in Docker; no native invocation or breakpoint. */
public final class NativeLogLevel {
  public static void main(String[] args) throws Exception {
    if (!Files.exists(Path.of("/.dockerenv")) && !Files.exists(Path.of("/run/.containerenv")))
      throw new IllegalStateException("Android lab container only");
    int level=args.length==0?2:Integer.parseInt(args[0]);
    if(level<0||level>3)throw new IllegalArgumentException("Native logging level0..3 required");
    AttachingConnector connector=Bootstrap.virtualMachineManager().attachingConnectors().stream()
      .filter(c->c.name().equals("com.sun.jdi.SocketAttach")).findFirst().orElseThrow();
    var options=connector.defaultArguments();
    options.get("hostname").setValue("127.0.0.1");
    options.get("port").setValue("18701");
    VirtualMachine vm=connector.attach(options);
    try {
      long deadline=System.currentTimeMillis()+20000;
      ClassType jni=null;
      while(System.currentTimeMillis()<deadline){
        var types=vm.classesByName("com.vshower.rann.RMJNIMethod");
        if(!types.isEmpty()&&((ClassType)types.get(0)).isInitialized()){
          jni=(ClassType)types.get(0);break;
        }
        Thread.sleep(100);
      }
      if(jni==null||vm.classesByName("com.vshower.instrumented.InstrumentedActivity").isEmpty())
        throw new IllegalStateException("Instrumented lab app not initialized");
      ClassType telemetry=(ClassType)vm.classesByName("com.vshower.instrumented.Telemetry").get(0);
      Field installed=telemetry.fieldByName("installed");
      if(((BooleanValue)telemetry.getValue(installed)).value()){
        telemetry.setValue(installed,vm.mirrorOf(false));
        System.out.println("Fast playback: periodic in-app telemetry stopped gracefully");
      }else{
        System.out.println("Fast playback diagnostics already quiet");
      }
    }finally{vm.dispose();}
  }
}
