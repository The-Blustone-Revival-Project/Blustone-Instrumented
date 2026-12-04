/* Disposable Android app_process overlay; no APK install or game APIs/data. */
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.os.SystemClock;
import android.view.Surface;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;

public final class LabFramePattern {
    private static Object call(Object object,String name,Class<?>[] types,Object... values) throws Exception {
        Method method=object.getClass().getDeclaredMethod(name,types);
        method.setAccessible(true);return method.invoke(object,values);
    }
    public static void main(String[] args) throws Exception {
        System.out.println("PROBE_PID "+android.os.Process.myPid());
        int frames=args.length>0?Integer.parseInt(args[0]):600;
        if(frames<1||frames>1800)throw new IllegalArgumentException("Bounded1..1800 frames");
        Thread watchdog=new Thread(() -> {
            SystemClock.sleep(45000);
            System.err.println("Frame-pattern probe exceeded45 seconds; stopping only itself");
            android.os.Process.killProcess(android.os.Process.myPid());
        },"LabFramePatternWatchdog");
        watchdog.setDaemon(true);watchdog.start();
        Class<?> sc=Class.forName("android.view.SurfaceControl");
        Class<?> builderClass=Class.forName("android.view.SurfaceControl$Builder");
        Constructor<?> constructor=builderClass.getDeclaredConstructor();constructor.setAccessible(true);
        Object builder=constructor.newInstance();
        call(builder,"setName",new Class<?>[]{String.class},"BlustoneLabFramePattern");
        call(builder,"setBufferSize",new Class<?>[]{int.class,int.class},720,1280);
        call(builder,"setFormat",new Class<?>[]{int.class},PixelFormat.RGBA_8888);
        Object control=call(builder,"build",new Class<?>[]{});
        Class<?> transactionClass=Class.forName("android.view.SurfaceControl$Transaction");
        Object transaction=transactionClass.getDeclaredConstructor().newInstance();
        Surface surface=null;
        try {
            call(transaction,"setLayer",new Class<?>[]{sc,int.class},control,Integer.MAX_VALUE-1);
            call(transaction,"setLayerStack",new Class<?>[]{sc,int.class},control,0);
            call(transaction,"show",new Class<?>[]{sc},control);
            call(transaction,"apply",new Class<?>[]{});
            Constructor<Surface> surfaceConstructor=Surface.class.getDeclaredConstructor(sc);
            surfaceConstructor.setAccessible(true);surface=surfaceConstructor.newInstance(control);
            Paint paint=new Paint();paint.setAntiAlias(false);
            long origin=SystemClock.elapsedRealtimeNanos();
            for(int frame=1;frame<=frames;frame++) {
                long target=origin+(frame-1)*16666667L;
                long remaining=target-SystemClock.elapsedRealtimeNanos();
                if(remaining>0)SystemClock.sleep((remaining+999999)/1000000);
                Canvas canvas=surface.lockCanvas(null);
                try {
                    for(int column=0;column<32;column++) {
                        int bit=(frame>>(column%16))&1;if(column>=16)bit^=1;
                        int value=bit==1?231:18;paint.setColor(Color.rgb(value,value,value));
                        canvas.drawRect(column*22.5f,0,(column+1)*22.5f,1280,paint);
                    }
                } finally { surface.unlockCanvasAndPost(canvas); }
                System.out.println("POST "+frame+" "+SystemClock.elapsedRealtimeNanos());
            }
        } finally {
            if(surface!=null)surface.release();
            try {call(transaction,"remove",new Class<?>[]{sc},control);call(transaction,"apply",new Class<?>[]{});} finally {
                call(control,"release",new Class<?>[]{});call(transaction,"close",new Class<?>[]{});
            }
        }
    }
}
