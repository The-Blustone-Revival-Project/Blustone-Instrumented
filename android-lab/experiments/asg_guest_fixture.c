/* Android x86 GLES2 transport ordering fixture; no game files or APIs. */
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <stdio.h>
#include <stdlib.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line%d EGL%x GL%x\n",__LINE__,eglGetError(),glGetError()); return 1; } } while (0)
static GLuint shader(GLenum kind,const char *text) {
    GLuint s=glCreateShader(kind);glShaderSource(s,1,&text,NULL);glCompileShader(s);
    GLint ok=0;glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
    if (!ok) { char log[1024];glGetShaderInfoLog(s,sizeof(log),NULL,log);fprintf(stderr,"shader:%s\n",log);exit(2); }
    return s;
}
int main(int argc,char **argv) {
    (void)argv;const int mixed=argc>1;
    EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY);CHECK(d!=EGL_NO_DISPLAY);
    CHECK(eglInitialize(d,NULL,NULL));
    const EGLint configAttrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_NONE};
    EGLConfig config;EGLint count=0;CHECK(eglChooseConfig(d,configAttrs,&config,1,&count)&&count==1);
    const EGLint surfaceAttrs[]={EGL_WIDTH,64,EGL_HEIGHT,64,EGL_NONE};
    EGLSurface surface=eglCreatePbufferSurface(d,config,surfaceAttrs);CHECK(surface!=EGL_NO_SURFACE);
    const EGLint contextAttrs[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    EGLContext context=eglCreateContext(d,config,EGL_NO_CONTEXT,contextAttrs);CHECK(context!=EGL_NO_CONTEXT);
    CHECK(eglMakeCurrent(d,surface,surface,context));
    GLuint vs=shader(GL_VERTEX_SHADER,"attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}");
    GLuint fs=shader(GL_FRAGMENT_SHADER,"precision mediump float;uniform vec4 color;void main(){gl_FragColor=color;}");
    GLuint program=glCreateProgram();glAttachShader(program,vs);glAttachShader(program,fs);glBindAttribLocation(program,0,"p");glLinkProgram(program);
    GLint linked=0;glGetProgramiv(program,GL_LINK_STATUS,&linked);CHECK(linked);glUseProgram(program);
    GLint color=glGetUniformLocation(program,"color");CHECK(color>=0);
    const GLfloat vertices[]={-1,-1,1,-1,-1,1,1,1};
    glBindBuffer(GL_ARRAY_BUFFER,0);glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,vertices);glEnableVertexAttribArray(0);
    glDisable(GL_DITHER);glDisable(GL_BLEND);glDisable(GL_DEPTH_TEST);glViewport(0,0,64,64);
    GLuint texture=0,framebuffer=0;
    if (mixed) {
        glGenTextures(1,&texture);glGenFramebuffers(1,&framebuffer);
        glBindTexture(GL_TEXTURE_2D,texture);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
        glBindTexture(GL_TEXTURE_2D,0);
    }
    for (int batch=0;batch<200;batch++) {
        int channel=0;
        for (int draw=0;draw<128;draw++) {
            if (mixed && draw==64) {
                /* 64KiB uploads cross both4KiB and32KiB transfer boundaries
                 * with earlier draws still queued; verify actual uploaded data. */
                unsigned char upload[128*128*4];int uploaded=(batch+1)%3;
                for (unsigned i=0;i<sizeof(upload);i++) upload[i]=((i%4)==(unsigned)uploaded||i%4==3)?255:0;
                glBindTexture(GL_TEXTURE_2D,texture);
                glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,128,128,0,GL_RGBA,GL_UNSIGNED_BYTE,upload);
                glBindFramebuffer(GL_FRAMEBUFFER,framebuffer);
                glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,texture,0);
                CHECK(glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE);
                unsigned char received[4]={0};glReadPixels(32,32,1,1,GL_RGBA,GL_UNSIGNED_BYTE,received);
                CHECK(glGetError()==GL_NO_ERROR);
                for (int c=0;c<4;c++) CHECK(received[c]==((c==uploaded||c==3)?255:0));
                glBindFramebuffer(GL_FRAMEBUFFER,0);glBindTexture(GL_TEXTURE_2D,0);
            }
            channel=(batch*128+draw)%3;
            glUniform4f(color,channel==0,channel==1,channel==2,1);
            glDrawArrays(GL_TRIANGLE_STRIP,0,4);
        }
        unsigned char pixel[4]={0};glReadPixels(32,32,1,1,GL_RGBA,GL_UNSIGNED_BYTE,pixel);
        CHECK(glGetError()==GL_NO_ERROR);
        for (int c=0;c<4;c++) CHECK(pixel[c]==((c==channel||c==3)?255:0));
    }
    if (mixed) { glDeleteTextures(1,&texture);glDeleteFramebuffers(1,&framebuffer); }
    glDeleteProgram(program);glDeleteShader(vs);glDeleteShader(fs);
    CHECK(eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT));
    CHECK(eglDestroyContext(d,context));CHECK(eglDestroySurface(d,surface));CHECK(eglTerminate(d));
    printf("PASS 25600 queued draws, %d ordered pixel reads, %d bulk uploads; game state untouched\n",mixed?400:200,mixed?200:0);return 0;
}
