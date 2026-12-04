/* Bounded idle-context/BO-churn reproducer; no emulator, account or saves. */
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
static void rss(int frame) {
 FILE *f=fopen("/proc/self/status","r"); char line[256];
 while(f && fgets(line,sizeof(line),f)) if(!strncmp(line,"VmRSS:",6)) printf("frame=%d %s",frame,line);
 if(f) fclose(f);
 fflush(stdout);
}
int main(int argc,char **argv) {
 int frames=argc>1?atoi(argv[1]):20000; if(frames<1||frames>200000)return 2;
 int indexed=argc>2 && !strcmp(argv[2],"desktop-shared-indexed");
 int shared=indexed || (argc>2 && !strcmp(argv[2],"desktop-shared"));
 int owners=shared || (argc>2 && !strcmp(argv[2],"desktop-owner"));
 int orphan=owners || (argc>2 && !strcmp(argv[2],"desktop-orphan"));
 int desktop=orphan || (argc>2 && !strcmp(argv[2],"desktop-subdata"));
 int subdata=desktop || (argc>2 && !strcmp(argv[2],"subdata"));
 int buffers=subdata || (argc>2 && !strcmp(argv[2],"buffers"));
 EGLDisplay d=eglGetDisplay(EGL_DEFAULT_DISPLAY); EGLint major,minor,n;
 if(!eglInitialize(d,&major,&minor))return 3;
 eglBindAPI(desktop?EGL_OPENGL_API:EGL_OPENGL_ES_API);
 EGLint a[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,desktop?EGL_OPENGL_BIT:EGL_OPENGL_ES3_BIT,EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
 EGLConfig c;if(!eglChooseConfig(d,a,&c,1,&n)||n!=1)return 4;
 EGLint pa[]={EGL_WIDTH,32,EGL_HEIGHT,32,EGL_NONE},ca[]={EGL_CONTEXT_CLIENT_VERSION,3,EGL_NONE};
 EGLSurface s=eglCreatePbufferSurface(d,c,pa);EGLint desktop_ca[]={EGL_CONTEXT_MAJOR_VERSION,4,EGL_CONTEXT_MINOR_VERSION,6,EGL_CONTEXT_OPENGL_PROFILE_MASK,EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT,EGL_NONE};EGLContext ctx[64];
 for(int i=0;i<64;i++) {
  ctx[i]=eglCreateContext(d,c,(shared && i)?ctx[0]:EGL_NO_CONTEXT,desktop?desktop_ca:ca);
  if(ctx[i]==EGL_NO_CONTEXT||!eglMakeCurrent(d,s,s,ctx[i]))return 5;
  glClearColor(0,0,0,1);glClear(GL_COLOR_BUFFER_BIT);glFinish();
 }
 printf("renderer=%s version=%s\n",glGetString(GL_RENDERER),glGetString(GL_VERSION));
 if(!strstr((const char*)glGetString(GL_RENDERER),"D3D12") || !strstr((const char*)glGetString(GL_RENDERER),"NVIDIA"))return 8;
 rss(0);
 int workers=0;DIR *tasks=opendir("/proc/self/task");struct dirent *ent;
 if(tasks){while((ent=readdir(tasks))){char path[320],name[128];snprintf(path,sizeof(path),"/proc/self/task/%s/comm",ent->d_name);FILE *f=fopen(path,"r");if(f){if(fgets(name,sizeof(name),f)&&strstr(name,"gdrv"))workers++;fclose(f);}}closedir(tasks);}
 printf("threadedWorkers=%d desktop=%d\n",workers,desktop);fflush(stdout);
 GLuint program=0,vbo=0,vao=0,ebo=0,held[4096];
 int held_count=0;
 if(buffers) {
  glGenVertexArrays(1,&vao);glBindVertexArray(vao);
  const char *vs="#version 300 es\nlayout(location=0) in vec2 p;void main(){gl_Position=vec4(p,0,1);}";
  const char *fs="#version 300 es\nprecision mediump float;out vec4 c;void main(){c=vec4(.2,.4,.6,1);}";
  GLuint a=glCreateShader(GL_VERTEX_SHADER),b=glCreateShader(GL_FRAGMENT_SHADER);
  glShaderSource(a,1,&vs,NULL);glCompileShader(a);glShaderSource(b,1,&fs,NULL);glCompileShader(b);
  program=glCreateProgram();glAttachShader(program,a);glAttachShader(program,b);glLinkProgram(program);
  GLint linked=0;glGetProgramiv(program,GL_LINK_STATUS,&linked);if(!linked)return 10;
  glDeleteShader(a);glDeleteShader(b);glUseProgram(program);glGenBuffers(1,&vbo);if(indexed)glGenBuffers(1,&ebo);
  if(owners){held_count=4096;glGenBuffers(held_count,held);for(int j=0;j<held_count;j++){glBindBuffer(GL_ARRAY_BUFFER,held[j]);glBufferData(GL_ARRAY_BUFFER,4096,NULL,GL_DYNAMIC_DRAW);if(!glMapBufferRange(GL_ARRAY_BUFFER,0,4096,GL_MAP_WRITE_BIT|GL_MAP_UNSYNCHRONIZED_BIT))return 13;}}
  if(subdata){glBindBuffer(GL_ARRAY_BUFFER,vbo);glBufferData(GL_ARRAY_BUFFER,65536,NULL,GL_DYNAMIC_DRAW);}
 }
 GLuint fb;glGenFramebuffers(1,&fb);glBindFramebuffer(GL_FRAMEBUFFER,fb);
 for(int i=1;i<=frames;i++) {
  GLuint tex;glGenTextures(1,&tex);glBindTexture(GL_TEXTURE_2D,tex);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,32,32,0,GL_RGBA,GL_UNSIGNED_BYTE,NULL);
  glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,tex,0);
  if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE)return 6;
  glClearColor((i%255)/255.0f,0.2f,0.3f,1);glClear(GL_COLOR_BUFFER_BIT);glFinish();
  if(i%1000==0) { unsigned char px[4]; glReadPixels(0,0,1,1,GL_RGBA,GL_UNSIGNED_BYTE,px);
   if(abs((int)px[0]-(i%255))>1 || abs((int)px[1]-51)>1 || abs((int)px[2]-77)>1 || px[3]!=255)return 9; }
  if(buffers) {
   const float vertices[]={-1,-1,3,-1,-1,3};
   glBindBuffer(GL_ARRAY_BUFFER,vbo);
   glEnableVertexAttribArray(0);glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,NULL);glViewport(0,0,32,32);
   if(subdata) {
    for(int tile=0;tile<32;tile++) {
     float l=-1+(tile%8)*.25f,r=l+.25f,b=-1+(tile/8)*.5f,t=b+.5f;
     float v[]={l,b,r,b,l,t,l,t,r,b,r,t};
     if(orphan){static float payload[16384];memcpy(payload,v,sizeof(v));glBufferData(GL_ARRAY_BUFFER,shared && (tile&1)?sizeof(payload)/2:sizeof(payload),payload,GL_STREAM_DRAW);}
     else glBufferSubData(GL_ARRAY_BUFFER,0,sizeof(v),v);
     if(indexed){
      const unsigned short ix[12]={0,1,2,3,4,5,0,0,0,0,0,0};
      glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,ebo);
      glBufferData(GL_ELEMENT_ARRAY_BUFFER,(tile&1)?12:24,ix,GL_STREAM_DRAW);
      glDrawElements(GL_TRIANGLES,6,GL_UNSIGNED_SHORT,NULL);
     }else glDrawArrays(GL_TRIANGLES,0,6);
    }
   } else {
    glBufferData(GL_ARRAY_BUFFER,4096*(1+i%129),NULL,GL_DYNAMIC_DRAW);
    glBufferSubData(GL_ARRAY_BUFFER,0,sizeof(vertices),vertices);glDrawArrays(GL_TRIANGLES,0,3);
   }
   glFinish();
   if(subdata && (i==1 || i%1000==0)) {
    unsigned char pixels[32*32*4];glReadPixels(0,0,32,32,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
    for(int tile=0;tile<32;tile++) {
     unsigned char *px=&pixels[((tile/8*8+4)*32+tile%8*4+2)*4];
     if(abs((int)px[0]-51)>1||abs((int)px[1]-102)>1||abs((int)px[2]-153)>1||px[3]!=255)return 12;
    }
   }
   if(i%1000==0) { unsigned char px[4];glReadPixels(16,16,1,1,GL_RGBA,GL_UNSIGNED_BYTE,px);
    if(abs((int)px[0]-51)>1||abs((int)px[1]-102)>1||abs((int)px[2]-153)>1||px[3]!=255)return 11; }
  }
  glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,0,0);glDeleteTextures(1,&tex);
  if(owners && i==2300){for(int j=0;j<held_count;j++){glBindBuffer(GL_ARRAY_BUFFER,held[j]);if(!glUnmapBuffer(GL_ARRAY_BUFFER))return 14;}glBindBuffer(GL_ARRAY_BUFFER,vbo);glDeleteBuffers(held_count,held);held_count=0;glFinish();printf("heldResourcesReleased=1\n");fflush(stdout);}
  if(glGetError()!=GL_NO_ERROR)return 7;
  if(i%1000==0)rss(i);
 }
 if(indexed)glDeleteBuffers(1,&ebo);
 if(held_count)glDeleteBuffers(held_count,held);
 if(buffers){glDeleteBuffers(1,&vbo);glDeleteProgram(program);glDeleteVertexArrays(1,&vao);}
 glDeleteFramebuffers(1,&fb);eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
 for(int i=0;i<64;i++)eglDestroyContext(d,ctx[i]);
 eglDestroySurface(d,s);eglTerminate(d);return 0;
}
