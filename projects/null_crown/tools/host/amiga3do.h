/* tools/fightcheck.c: what data.c takes from the Amiga layer, on the host */
#include <stdlib.h>
typedef int LONG;
typedef const char *CONST_STRPTR;
void *amiga_load_file(CONST_STRPTR path, LONG *len);
#define FreeVec free
