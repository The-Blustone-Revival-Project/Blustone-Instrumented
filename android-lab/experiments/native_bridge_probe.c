/* One-process linker/API compatibility probe; does not select a native bridge,
 * initialize ART, launch the game or change Android properties/files. */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
int main(int argc,char **argv) {
    if (argc!=2) { fprintf(stderr,"usage: native_bridge_probe /path/to/library.so\n");return 2; }
    void *handle=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL);
    if (!handle) { fprintf(stderr,"DLOPEN FAILED: %s\n",dlerror());return 1; }
    const uint32_t *version=(const uint32_t*)dlsym(handle,"NativeBridgeItf");
    if (!version) { fprintf(stderr,"NativeBridgeItf missing: %s\n",dlerror());return 1; }
    printf("DLOPEN PASS; NativeBridgeItf version=%u; bridge not initialized\n",*version);
    /* Process exit reclaims mappings; no runtime callbacks are invoked. */
    return 0;
}
