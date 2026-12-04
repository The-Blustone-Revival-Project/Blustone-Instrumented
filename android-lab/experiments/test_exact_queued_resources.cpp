#include "util/u_threaded_context.h"
#include "util/u_inlines.h"
#include <cstdio>
#include <cstdlib>
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"exact queued-resource check failed at %d\n",__LINE__); return 1; } } while(0)
int main() {
 struct tc_buffer_list list = {};
 uintptr_t table[TC_QUEUED_RESOURCE_CAPACITY] = {};
 list.queued_resources=table;
 struct threaded_resource a = {}, b = {};
 pipe_reference_init(&a.b.reference,1);pipe_reference_init(&b.b.reference,1);
 a.buffer_id_unique=7;b.buffer_id_unique=7+TC_BUFFER_ID_MASK+1;
 CHECK((a.buffer_id_unique&TC_BUFFER_ID_MASK)==(b.buffer_id_unique&TC_BUFFER_ID_MASK));
 tc_record_queued_resource(&list,&a.b);
 CHECK(tc_queued_resource_contains(&list,&a.b));CHECK(!tc_queued_resource_contains(&list,&b.b));
 a.buffer_id_unique+=123;CHECK(tc_queued_resource_contains(&list,&a.b));
 tc_record_queued_resource(&list,&a.b);
 unsigned used=0;for(auto value:table)used+=value!=0;CHECK(used==1);
 uintptr_t collision=(uintptr_t)&a.b+16;
 while(tc_queued_resource_hash(collision)!=tc_queued_resource_hash((uintptr_t)&a.b))collision+=16;
 tc_record_queued_resource(&list,(struct pipe_resource*)collision);
 CHECK(tc_queued_resource_contains(&list,(struct pipe_resource*)collision));
 for(unsigned i=1;i<=TC_QUEUED_RESOURCE_CAPACITY+1;i++)tc_record_queued_resource(&list,(struct pipe_resource*)(uintptr_t)(0x10000000+i*16));
 CHECK(list.queued_resources_overflow);CHECK(tc_queued_resource_contains(&list,(struct pipe_resource*)(uintptr_t)0xabcdef00));
 for(auto &value:table)p_atomic_set(&value,0);
 p_atomic_set(&list.queued_resources_overflow,0);
 CHECK(!tc_queued_resource_contains(&list,&a.b));
 list.queued_resources=nullptr;CHECK(tc_queued_resource_contains(&list,&a.b));
 CHECK(a.b.reference.count==1&&b.b.reference.count==1);
 std::puts("exact queued-resource tests PASS: ID collision, generation change, duplicate, probe collision, overflow, clear, allocation failure, no owning refs");return 0;
}
