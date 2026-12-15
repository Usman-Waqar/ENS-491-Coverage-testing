/* Fault-injecting allocator for INI_CUSTOM_ALLOCATOR=1, INI_USE_STACK=0 builds.
   INI_FAIL_MALLOC_FROM=N  : the N-th and every later ini_malloc call returns NULL
   INI_FAIL_REALLOC_FROM=N : the N-th and every later ini_realloc call returns NULL
   Failing every call from N on keeps the driver's differential oracle meaningful:
   the primary and the reference parse both see the failure. */
#include <stdlib.h>

static long env_n(const char* name)
{
    const char* s = getenv(name);
    return s ? strtol(s, NULL, 10) : 0;
}

static long n_malloc, n_realloc;

void* ini_malloc(size_t size)
{
    long from = env_n("INI_FAIL_MALLOC_FROM");
    n_malloc++;
    if (from > 0 && n_malloc >= from)
        return NULL;
    return malloc(size);
}

void ini_free(void* ptr)
{
    free(ptr);
}

void* ini_realloc(void* ptr, size_t size)
{
    long from = env_n("INI_FAIL_REALLOC_FROM");
    n_realloc++;
    if (from > 0 && n_realloc >= from)
        return NULL;
    return realloc(ptr, size);
}
