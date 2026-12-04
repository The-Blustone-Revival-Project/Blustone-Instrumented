/* Bounded sampled allocation bookkeeping. No payload access, replacement or free. */
extern int backtrace(void**,int);
extern int vsnprintf(char*,Word,const char*,__builtin_va_list);
struct DlInfo {const char* file;void* base;const char* name;void* address;};
extern int dladdr(const void*,struct DlInfo*);
#define TRACE_CAP 65536
#define TRACE_DEPTH 12
#define TRACE_GROUPS 4096
struct TraceEntry {Word ptr,size,weight;unsigned depth;Word pc[TRACE_DEPTH];};
struct TraceGroup {Word sampled,estimated,count;unsigned depth;Word pc[TRACE_DEPTH];};
static struct TraceEntry trace_entries[TRACE_CAP],trace_copy[TRACE_CAP];
static struct TraceGroup trace_groups[TRACE_GROUPS];
static volatile int trace_lock;
static Word trace_sequence,trace_dropped;
static __thread int trace_guard __attribute__((tls_model("initial-exec")));
static int (*trace_stack)(void**,int,int);
static int (*trace_remove_new)(void(*)(const void*,Word));
static int (*trace_remove_delete)(void(*)(const void*));
static int trace_enabled,trace_test_new,trace_test_delete;
extern void* malloc(Word);
extern void free(void*);
static void trace_acquire(void){while(__sync_lock_test_and_set(&trace_lock,1))__asm__ volatile("pause");}
static void trace_release(void){__sync_lock_release(&trace_lock);}
static Word trace_hash(Word p){p^=p>>30;p*=0xbf58476d1ce4e5b9UL;p^=p>>27;p*=0x94d049bb133111ebUL;return p^(p>>31);}
static void trace_new(const void* pointer,Word size){
 if(!pointer||trace_guard)return;
 Word sequence=__sync_fetch_and_add(&trace_sequence,1),weight=size>=1048576?1:1024;
 if(weight!=1&&(trace_hash(sequence)&1023))return;
 trace_guard=1;void* stack[TRACE_DEPTH];int depth=trace_stack(stack,TRACE_DEPTH,0);if(depth<=0)depth=backtrace(stack,TRACE_DEPTH);
 if(depth<=0){trace_guard=0;return;}if(depth>TRACE_DEPTH)depth=TRACE_DEPTH;
 Word key=(Word)pointer,index=trace_hash(key>>4)&(TRACE_CAP-1),free_slot=TRACE_CAP;
 trace_acquire();
 for(unsigned probe=0;probe<64;probe++){
  Word at=(index+probe)&(TRACE_CAP-1),old=trace_entries[at].ptr;
  if(old==key){free_slot=at;break;}
  if(old<=1&&free_slot==TRACE_CAP)free_slot=at;
  if(!old)break;
 }
 if(free_slot<TRACE_CAP){struct TraceEntry* entry=&trace_entries[free_slot];entry->ptr=key;entry->size=size;entry->weight=weight;entry->depth=(unsigned)depth;for(int i=0;i<depth;i++)entry->pc[i]=(Word)stack[i];}
 else trace_dropped++;
 trace_release();trace_guard=0;
}
static void trace_delete(const void* pointer){
 if(!pointer||trace_guard)return;trace_guard=1;
 Word key=(Word)pointer,index=trace_hash(key>>4)&(TRACE_CAP-1);trace_acquire();
 for(unsigned probe=0;probe<64;probe++){
  struct TraceEntry* entry=&trace_entries[(index+probe)&(TRACE_CAP-1)];
  if(!entry->ptr)break;if(entry->ptr==key){entry->ptr=1;break;}
 }
 trace_release();trace_guard=0;
}
static int trace_contains_pointer(Word key){
 int found=0;Word index=trace_hash(key>>4)&(TRACE_CAP-1);trace_acquire();
 for(unsigned probe=0;probe<64;probe++){Word p=trace_entries[(index+probe)&(TRACE_CAP-1)].ptr;if(!p)break;if(p==key){found=1;break;}}
 trace_release();return found;
}
static void trace_begin(void){
 const char* flag=getenv("LAB_MALLOC_TRACE");if(!flag||flag[0]!='1')return;
 trace_guard=1;void* warm[TRACE_DEPTH];backtrace(warm,TRACE_DEPTH);
 int (*add_new)(void(*)(const void*,Word))=(void*)dlsym(0,"MallocHook_AddNewHook");
 int (*add_delete)(void(*)(const void*))=(void*)dlsym(0,"MallocHook_AddDeleteHook");
 trace_remove_new=(void*)dlsym(0,"MallocHook_RemoveNewHook");trace_remove_delete=(void*)dlsym(0,"MallocHook_RemoveDeleteHook");trace_stack=(void*)dlsym(0,"MallocHook_GetCallerStackTrace");
 if(add_new&&add_delete&&trace_remove_new&&trace_remove_delete&&trace_stack){
  int a=add_new(trace_new),b=add_delete(trace_delete);
  if(a&&b)trace_enabled=1;else{if(a)trace_remove_new(trace_new);if(b)trace_remove_delete(trace_delete);}
 }
 trace_guard=0;
 if(trace_enabled){void* test=malloc(2097152);Word key=(Word)test;trace_test_new=trace_contains_pointer(key);free(test);trace_test_delete=!trace_contains_pointer(key);}
}
static void trace_line(int fd,const char* format,...){
 char buffer[1024];__builtin_va_list args;__builtin_va_start(args,format);int n=vsnprintf(buffer,sizeof(buffer),format,args);__builtin_va_end(args);
 if(n>0)write(fd,buffer,(Word)n<sizeof(buffer)?(Word)n:sizeof(buffer)-1);
}
static int trace_same(const struct TraceGroup* group,const struct TraceEntry* entry){if(group->depth!=entry->depth)return 0;for(unsigned i=0;i<entry->depth;i++)if(group->pc[i]!=entry->pc[i])return 0;return 1;}
static void trace_dump(int fd){
 trace_guard=1;
 trace_line(fd,"ALLOCATION_TRACE enabled=%d calls=%lu dropped=%lu; weighted values are sampled estimates\n",trace_enabled,trace_sequence,trace_dropped);
 trace_line(fd,"TRACE_SELFTEST new=%d delete=%d\n",trace_test_new,trace_test_delete);
 if(!trace_enabled){trace_guard=0;return;}
 trace_acquire();for(unsigned i=0;i<TRACE_CAP;i++)trace_copy[i]=trace_entries[i];trace_release();
 for(unsigned i=0;i<TRACE_GROUPS;i++)trace_groups[i].count=0;
 for(unsigned i=0;i<TRACE_CAP;i++){
  struct TraceEntry* entry=&trace_copy[i];if(entry->ptr<=1)continue;
  Word hash=0;for(unsigned k=0;k<entry->depth;k++)hash=trace_hash(hash^entry->pc[k]);
  for(unsigned probe=0;probe<64;probe++){
   struct TraceGroup* group=&trace_groups[(hash+probe)&(TRACE_GROUPS-1)];
   if(!group->count){group->depth=entry->depth;for(unsigned k=0;k<entry->depth;k++)group->pc[k]=entry->pc[k];group->sampled=0;group->estimated=0;}
   else if(!trace_same(group,entry))continue;
   group->count++;group->sampled+=entry->size;group->estimated+=entry->size*entry->weight;break;
  }
 }
 for(unsigned rank=0;rank<32;rank++){
  struct TraceGroup* best=0;for(unsigned i=0;i<TRACE_GROUPS;i++)if(trace_groups[i].count&&(!best||trace_groups[i].estimated>best->estimated))best=&trace_groups[i];
  if(!best)break;
  trace_line(fd,"TRACE rank=%u sampled_live=%lu weighted_estimate=%lu samples=%lu\n",rank,best->sampled,best->estimated,best->count);
  for(unsigned i=0;i<best->depth;i++){
   struct DlInfo info={0};int known=dladdr((void*)best->pc[i],&info);
   trace_line(fd,"  pc=%p module=%s offset=%lx symbol=%s\n",(void*)best->pc[i],known&&info.file?info.file:"?",known?(best->pc[i]-(Word)info.base):best->pc[i],known&&info.name?info.name:"?");
  }
  best->count=0;
 }
 trace_guard=0;
}
static void trace_end(void){if(trace_enabled){trace_guard=1;trace_remove_new(trace_new);trace_remove_delete(trace_delete);trace_enabled=0;trace_guard=0;}}
