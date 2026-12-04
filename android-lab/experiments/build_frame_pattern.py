"""Build the standalone app_process probe into ignored local storage; no install."""
import argparse,os,subprocess
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk',default=os.environ.get('ANDROID_HOME'))
    p.add_argument('--java-home',default=os.environ.get('JAVA_HOME'))
    p.add_argument('--platform',default='android-33')
    p.add_argument('--build-tools',default='37.0.0')
    args=p.parse_args()
    if not args.sdk or not args.java_home:p.error('Provide --sdk/--java-home or ANDROID_HOME/JAVA_HOME')
    sdk=Path(args.sdk).resolve();jdk=Path(args.java_home).resolve()
    root=Path(__file__).resolve().parents[2];output=root/'local/android-lab/native-bridge'
    classes=output/'pattern-classes';classes.mkdir(parents=True,exist_ok=True)
    jar=sdk/'platforms'/args.platform/'android.jar'
    javac=jdk/'bin'/('javac.exe' if os.name=='nt' else 'javac')
    d8=sdk/'build-tools'/args.build_tools/('d8.bat' if os.name=='nt' else 'd8')
    for path in (jar,javac,d8):
        if not path.is_file():raise FileNotFoundError(path)
    subprocess.run([str(javac),'--release','8','-Xlint:-options','-classpath',str(jar),'-d',str(classes),str(Path(__file__).with_name('LabFramePattern.java'))],check=True)
    env=dict(os.environ,JAVA_HOME=str(jdk))
    target=output/'lab-frame-pattern.jar'
    subprocess.run([str(d8),'--lib',str(jar),'--min-api','30','--output',str(target),*[str(path) for path in classes.glob('LabFramePattern*.class')]],check=True,env=env)
    print('Built',target,'; no app install, launch or game changes')

if __name__=='__main__':main()
