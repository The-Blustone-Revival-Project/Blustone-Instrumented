/* Read-only host allocator metadata; never reads guest/app memory. */
typedef unsigned long Word;
typedef long Signed;
typedef unsigned long Thread;
extern char* getenv(const char*);
extern Signed readlink(const char*,char*,Word);
extern int pthread_create(Thread*,const void*,void*(*)(void*),void*);
extern int pthread_detach(Thread);
extern int usleep(unsigned int);
extern void* dlsym(void*,const char*);
extern int open(const char*,int,...);
extern Signed write(int,const void*,Word);
extern int close(int);
extern int getpid(void);
extern int snprintf(char*,Word,const char*,...);
extern int clock_gettime(int,void*);
struct Timespec { Signed sec,nsec; };
static Word length(const char* s,Word max){Word n=0;while(n<max&&s[n])n++;return n;}
static int contains(const char* s,const char* needle){for(Word i=0;s[i];i++){Word j=0;while(needle[j]&&s[i+j]==needle[j])j++;if(!needle[j])return 1;}return 0;}
#ifdef LAB_HEAP_TRACE
#include "heap_trace.h"
#endif
static void* sample(void* unused){
 (void)unused;usleep(3000000);
#ifdef LAB_HEAP_TRACE
 trace_begin();
#endif
 const char* path=getenv("LAB_MALLOC_STATS_FILE");if(!path)return 0;
 int (*numeric)(const char*,Word*)=(void*)dlsym(0,"MallocExtension_GetNumericProperty");
 void (*stats)(char*,int)=(void*)dlsym(0,"MallocExtension_GetStats");
 const char* keys[]={"generic.current_allocated_bytes","generic.heap_size","tcmalloc.pageheap_free_bytes","tcmalloc.pageheap_unmapped_bytes","tcmalloc.current_total_thread_cache_bytes","tcmalloc.central_cache_free_bytes","tcmalloc.transfer_cache_free_bytes"};
 for(unsigned iteration=0;iteration<120;iteration++){
  int fd=open(path,1|64|1024,0600);if(fd<0)break;
  char header[512];struct Timespec now;clock_gettime(1,&now);
  int n=snprintf(header,sizeof(header),"sample=%u pid=%d mono=%ld.%09ld numeric=%d stats=%d\n",iteration,getpid(),now.sec,now.nsec,numeric!=0,stats!=0);if(n>0)write(fd,header,(Word)n);
  if(numeric)for(unsigned k=0;k<sizeof(keys)/sizeof(keys[0]);k++){
   Word value=0;int available=numeric(keys[k],&value);
   n=snprintf(header,sizeof(header),"%s available=%d bytes=%lu\n",keys[k],available,value);if(n>0)write(fd,header,(Word)n);
  }
  if(stats){char buffer[16384]={0};stats(buffer,sizeof(buffer));write(fd,buffer,length(buffer,sizeof(buffer)-1));}
#ifdef LAB_HEAP_TRACE
  trace_dump(fd);
#endif
  write(fd,"\n",1);close(fd);usleep(30000000);
 }
#ifdef LAB_HEAP_TRACE
 trace_end();
#endif
 return 0;
}
__attribute__((constructor)) static void begin(void){
 if(!getenv("LAB_MALLOC_STATS_FILE"))return;
 char exe[1024];Signed n=readlink("/proc/self/exe",exe,sizeof(exe)-1);if(n<0)return;exe[n]=0;
 if(!contains(exe,"qemu-system-x86_64"))return;
 Thread thread;if(!pthread_create(&thread,0,sample,0))pthread_detach(thread);
}
