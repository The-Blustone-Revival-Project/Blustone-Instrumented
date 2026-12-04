/* REJECTED performance prototype: correct state, but ~14fps under ARM translation.
 * Retained as research only; never enable by default. See NVENC qualification. */
/* App-scoped viewport state cache. No APK or gameplay state modification.
 * Android GLES layer ABI: developer.android.com/ndk/guides/rootless-debug-gles
 * Scope: the game's GLES2 glViewport/glGetIntegerv API; unknown state forwards.
 */
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <android/log.h>
#include <pthread.h>
#include <string.h>

typedef void* (*NextProc)(void*,const char*);
static EGLContext (*current_context)(void);
static EGLContext (*create_context)(EGLDisplay,EGLConfig,EGLContext,const EGLint*);
static EGLBoolean (*destroy_context)(EGLDisplay,EGLContext);
static void (*viewport)(GLint,GLint,GLsizei,GLsizei);
static void (*get_integer)(GLenum,GLint*);
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static unsigned replacement,logged,verified,mismatches;
struct Cached { EGLContext context; GLint value[4],maximum[2]; int valid,limits; };
static struct Cached states[64];
static struct Cached* state_for(EGLContext context) {
    for(unsigned i=0;i<64;i++)if(states[i].context==context)return &states[i];
    struct Cached* state=&states[(replacement++)%64];memset(state,0,sizeof(*state));state->context=context;return state;
}
static void forget(EGLContext context) {
    pthread_mutex_lock(&lock);
    for(unsigned i=0;i<64;i++)if(states[i].context==context)memset(&states[i],0,sizeof(states[i]));
    pthread_mutex_unlock(&lock);
}
static EGLContext cached_create(EGLDisplay d,EGLConfig c,EGLContext share,const EGLint* attrs) {
    EGLContext context=create_context(d,c,share,attrs);if(context!=EGL_NO_CONTEXT)forget(context);return context;
}
static EGLBoolean cached_destroy(EGLDisplay d,EGLContext c) {
    EGLBoolean ok=destroy_context(d,c);if(ok)forget(c);return ok;
}
static void cached_viewport(GLint x,GLint y,GLsizei width,GLsizei height) {
    if(!current_context||!get_integer){viewport(x,y,width,height);return;}
    EGLContext context=current_context();
    if(context==EGL_NO_CONTEXT){viewport(x,y,width,height);return;}
    GLint maximum[2]={0,0};int known;
    pthread_mutex_lock(&lock);struct Cached* state=state_for(context);known=state->limits;memcpy(maximum,state->maximum,sizeof(maximum));pthread_mutex_unlock(&lock);
    if(!known)get_integer(GL_MAX_VIEWPORT_DIMS,maximum);
    viewport(x,y,width,height);
    pthread_mutex_lock(&lock);state=state_for(context);
    if(!known){memcpy(state->maximum,maximum,sizeof(maximum));state->limits=maximum[0]>0&&maximum[1]>0;}
    /* Cache only values that need no implementation-specific clamping. */
    state->valid=state->limits&&x>=0&&y>=0&&width>=0&&height>=0&&x<=maximum[0]&&y<=maximum[1]&&width<=maximum[0]&&height<=maximum[1];
    if(state->valid){state->value[0]=x;state->value[1]=y;state->value[2]=width;state->value[3]=height;}
    pthread_mutex_unlock(&lock);
}
static void cached_get_integer(GLenum name,GLint* value) {
    if(name!=GL_VIEWPORT||!value){get_integer(name,value);return;}
    EGLContext context=current_context?current_context():EGL_NO_CONTEXT;
    if(name==GL_VIEWPORT&&value&&context!=EGL_NO_CONTEXT){
        int valid=0,announce=0,verify=0;
        pthread_mutex_lock(&lock);
        for(unsigned i=0;i<64;i++)if(states[i].context==context&&states[i].valid){memcpy(value,states[i].value,sizeof(states[i].value));valid=1;if(verified<300){verify=1;verified++;}if(!logged){logged=1;announce=1;}break;}
        pthread_mutex_unlock(&lock);
        if(valid&&verify){
            GLint actual[4];get_integer(name,actual);
            if(memcmp(actual,value,sizeof(actual))){
                pthread_mutex_lock(&lock);mismatches++;pthread_mutex_unlock(&lock);
                __android_log_print(ANDROID_LOG_ERROR,"BLUSTONE_GL_CACHE","viewport mismatch; actual value forwarded");
                memcpy(value,actual,sizeof(actual));forget(context);
            }
            if(verified==300)__android_log_print(ANDROID_LOG_INFO,"BLUSTONE_GL_CACHE","300 viewport checks finished; mismatches=%u",mismatches);
        }
        if(announce)__android_log_print(ANDROID_LOG_INFO,"BLUSTONE_GL_CACHE","verified-state viewport cache active");
        if(valid)return;
    }
    get_integer(name,value);
}
__attribute__((visibility("default"))) void AndroidGLESLayer_Initialize(void* id,NextProc next) {
    current_context=(void*)next(id,"eglGetCurrentContext");
    __android_log_print(ANDROID_LOG_INFO,"BLUSTONE_GL_CACHE","layer initialized");
}
__attribute__((visibility("default"))) void* AndroidGLESLayer_GetProcAddress(const char* name,void* next) {
    if(!strcmp(name,"eglCreateContext")){create_context=next;return cached_create;}
    if(!strcmp(name,"eglDestroyContext")){destroy_context=next;return cached_destroy;}
    if(!strcmp(name,"glViewport")){viewport=next;return cached_viewport;}
    if(!strcmp(name,"glGetIntegerv")){get_integer=next;return cached_get_integer;}
    return next;
}
