/* Host tool: the Iso Blaster engine's sound effects (src/sfx_synth.c, compiled in from the engine
 * checkout by tools/convert.py) as signed 8-bit samples at 11025 Hz, one file per effect:
 *   sfxdump <out_dir>   ->  <out_dir>/00.raw ... (SFX_COUNT files), and prints SFX_COUNT. */
#include <stdio.h>
#include <stdlib.h>

#include "sfx_synth.h"

int main(int argc, char **argv)
{
    int i;
    if (argc < 2) { fprintf(stderr, "usage: sfxdump <out_dir>\n"); return 1; }
    for (i = 0; i < SFX_COUNT; ++i) {
        int n = 0, k;
        int16_t *pcm = sfx_synth(i, 11025, &n);
        char path[512];
        FILE *f;
        snprintf(path, sizeof path, "%s/%02d.raw", argv[1], i);
        f = fopen(path, "wb");
        if (!f) { perror(path); return 1; }
        n &= ~1;                       /* Paula plays whole words */
        for (k = 0; k < n; ++k) fputc((signed char)(pcm[k] >> 8), f);
        fclose(f);
        free(pcm);
    }
    printf("%d\n", SFX_COUNT);
    return 0;
}
