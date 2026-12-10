/*
 * Files, the pack's strings.txt, fixed-point maths and the random numbers.
 */
#include <exec/types.h>
#include <string.h>
#include <stdio.h>
#include <stdarg.h>
#include "amiga3do.h"
#include "bridge_client.h"
#include "nc.h"

Session g_session;
unsigned long g_frame;

void nc_log(const char *fmt, ...)
{
    char buf[200];
    va_list ap;
    va_start(ap, fmt);
    vsprintf(buf, fmt, ap);
    va_end(ap);
    AB_I("%s", buf);
}

/* ---- files ---- */

void *load_file(const char *path, long *len)
{
    char full[96];
    LONG n = 0;
    void *p;
    sprintf(full, "PROGDIR:%s", path);
    p = amiga_load_file((CONST_STRPTR)full, &n);
    if (len) *len = (long)n;
    if (!p) nc_log("missing %s", path);
    return p;
}

void free_file(void *p) { if (p) FreeVec(p); }

int next_line(const char **cur, const char *end, char *line, int size)
{
    const char *p = *cur;
    int n = 0;
    if (p >= end) return 0;
    while (p < end && *p != '\n') {
        if (*p != '\r' && n < size - 1) line[n++] = *p;
        p++;
    }
    line[n] = 0;
    *cur = p < end ? p + 1 : p;
    return 1;
}

const char *read_word(const char *s, char *out, int size)
{
    int n = 0;
    while (*s == ' ' || *s == '\t') s++;
    while (*s && *s != ' ' && *s != '\t' && *s != '\n' && *s != '\r') {
        if (n < size - 1) out[n++] = *s;
        s++;
    }
    out[n] = 0;
    while (*s == ' ' || *s == '\t') s++;
    return s;
}

/* ---- strings.txt: "key = text" ---- */

#define MAXSTR 160
static char *str_buf;
static const char *str_key[MAXSTR], *str_val[MAXSTR];
static int nstr;

static char *trim(char *s)
{
    char *e;
    while (*s == ' ' || *s == '\t') s++;
    e = s + strlen(s);
    while (e > s && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\r' || e[-1] == '\n')) *--e = 0;
    return s;
}

void strings_load(void)
{
    long len;
    char *p, *line;
    str_buf = (char *)load_file("data/strings.txt", &len);
    nstr = 0;
    if (!str_buf) return;
    str_buf[len - 1] = 0;                  /* the file ends with a newline */
    for (p = str_buf; p && *p && nstr < MAXSTR; ) {
        char *nl = strchr(p, '\n'), *eq;
        line = p;
        if (nl) *nl = 0;
        p = nl ? nl + 1 : 0;
        line = trim(line);
        if (line[0] == '#' || !(eq = strchr(line, '='))) continue;
        *eq = 0;
        str_key[nstr] = trim(line);
        str_val[nstr] = trim(eq + 1);
        nstr++;
    }
}

const char *T(const char *key, const char *fallback)
{
    int i;
    for (i = 0; i < nstr; i++)
        if (strcmp(str_key[i], key) == 0) return str_val[i];
    return fallback;
}

/* ---- fixed point ---- */

fix fmul(fix a, fix b)
{
    /* 32 x 32 -> the middle 32 bits of the 64-bit product, without a long multiply (ARM60) */
    int neg = 0;
    unsigned long ua, ub, ah, al, bh, bl, r;
    if (a < 0) { a = -a; neg ^= 1; }
    if (b < 0) { b = -b; neg ^= 1; }
    ua = (unsigned long)a; ub = (unsigned long)b;
    ah = ua >> 16; al = ua & 0xFFFF; bh = ub >> 16; bl = ub & 0xFFFF;
    r = ((ah * bh) << 16) + ah * bl + al * bh + ((al * bl) >> 16);
    return neg ? -(fix)r : (fix)r;
}

fix fdiv(fix a, fix b)
{
    /* a / b in 16.16: long division, 16 extra bits of quotient */
    int neg = 0, i;
    unsigned long ua, ub, q, rem;
    if (b == 0) return a >= 0 ? 0x7FFFFFFFL : -0x7FFFFFFFL;
    if (a < 0) { a = -a; neg ^= 1; }
    if (b < 0) { b = -b; neg ^= 1; }
    ua = (unsigned long)a; ub = (unsigned long)b;
    q = ua / ub;
    rem = ua % ub;
    for (i = 0; i < 16; i++) {
        q <<= 1;
        rem <<= 1;
        if (rem >= ub) { rem -= ub; q |= 1; }
    }
    return neg ? -(fix)q : (fix)q;
}

#define SINN 1024
/* sin(i * 2pi / 1024) in 16.16 (no floating point library on the 3DO) */
static const fix sintab[SINN] = {
    0L, 402L, 804L, 1206L, 1608L, 2010L, 2412L, 2814L,
    3216L, 3617L, 4019L, 4420L, 4821L, 5222L, 5623L, 6023L,
    6424L, 6824L, 7224L, 7623L, 8022L, 8421L, 8820L, 9218L,
    9616L, 10014L, 10411L, 10808L, 11204L, 11600L, 11996L, 12391L,
    12785L, 13180L, 13573L, 13966L, 14359L, 14751L, 15143L, 15534L,
    15924L, 16314L, 16703L, 17091L, 17479L, 17867L, 18253L, 18639L,
    19024L, 19409L, 19792L, 20175L, 20557L, 20939L, 21320L, 21699L,
    22078L, 22457L, 22834L, 23210L, 23586L, 23961L, 24335L, 24708L,
    25080L, 25451L, 25821L, 26190L, 26558L, 26925L, 27291L, 27656L,
    28020L, 28383L, 28745L, 29106L, 29466L, 29824L, 30182L, 30538L,
    30893L, 31248L, 31600L, 31952L, 32303L, 32652L, 33000L, 33347L,
    33692L, 34037L, 34380L, 34721L, 35062L, 35401L, 35738L, 36075L,
    36410L, 36744L, 37076L, 37407L, 37736L, 38064L, 38391L, 38716L,
    39040L, 39362L, 39683L, 40002L, 40320L, 40636L, 40951L, 41264L,
    41576L, 41886L, 42194L, 42501L, 42806L, 43110L, 43412L, 43713L,
    44011L, 44308L, 44604L, 44898L, 45190L, 45480L, 45769L, 46056L,
    46341L, 46624L, 46906L, 47186L, 47464L, 47741L, 48015L, 48288L,
    48559L, 48828L, 49095L, 49361L, 49624L, 49886L, 50146L, 50404L,
    50660L, 50914L, 51166L, 51417L, 51665L, 51911L, 52156L, 52398L,
    52639L, 52878L, 53114L, 53349L, 53581L, 53812L, 54040L, 54267L,
    54491L, 54714L, 54934L, 55152L, 55368L, 55582L, 55794L, 56004L,
    56212L, 56418L, 56621L, 56823L, 57022L, 57219L, 57414L, 57607L,
    57798L, 57986L, 58172L, 58356L, 58538L, 58718L, 58896L, 59071L,
    59244L, 59415L, 59583L, 59750L, 59914L, 60075L, 60235L, 60392L,
    60547L, 60700L, 60851L, 60999L, 61145L, 61288L, 61429L, 61568L,
    61705L, 61839L, 61971L, 62101L, 62228L, 62353L, 62476L, 62596L,
    62714L, 62830L, 62943L, 63054L, 63162L, 63268L, 63372L, 63473L,
    63572L, 63668L, 63763L, 63854L, 63944L, 64031L, 64115L, 64197L,
    64277L, 64354L, 64429L, 64501L, 64571L, 64639L, 64704L, 64766L,
    64827L, 64884L, 64940L, 64993L, 65043L, 65091L, 65137L, 65180L,
    65220L, 65259L, 65294L, 65328L, 65358L, 65387L, 65413L, 65436L,
    65457L, 65476L, 65492L, 65505L, 65516L, 65525L, 65531L, 65535L,
    65536L, 65535L, 65531L, 65525L, 65516L, 65505L, 65492L, 65476L,
    65457L, 65436L, 65413L, 65387L, 65358L, 65328L, 65294L, 65259L,
    65220L, 65180L, 65137L, 65091L, 65043L, 64993L, 64940L, 64884L,
    64827L, 64766L, 64704L, 64639L, 64571L, 64501L, 64429L, 64354L,
    64277L, 64197L, 64115L, 64031L, 63944L, 63854L, 63763L, 63668L,
    63572L, 63473L, 63372L, 63268L, 63162L, 63054L, 62943L, 62830L,
    62714L, 62596L, 62476L, 62353L, 62228L, 62101L, 61971L, 61839L,
    61705L, 61568L, 61429L, 61288L, 61145L, 60999L, 60851L, 60700L,
    60547L, 60392L, 60235L, 60075L, 59914L, 59750L, 59583L, 59415L,
    59244L, 59071L, 58896L, 58718L, 58538L, 58356L, 58172L, 57986L,
    57798L, 57607L, 57414L, 57219L, 57022L, 56823L, 56621L, 56418L,
    56212L, 56004L, 55794L, 55582L, 55368L, 55152L, 54934L, 54714L,
    54491L, 54267L, 54040L, 53812L, 53581L, 53349L, 53114L, 52878L,
    52639L, 52398L, 52156L, 51911L, 51665L, 51417L, 51166L, 50914L,
    50660L, 50404L, 50146L, 49886L, 49624L, 49361L, 49095L, 48828L,
    48559L, 48288L, 48015L, 47741L, 47464L, 47186L, 46906L, 46624L,
    46341L, 46056L, 45769L, 45480L, 45190L, 44898L, 44604L, 44308L,
    44011L, 43713L, 43412L, 43110L, 42806L, 42501L, 42194L, 41886L,
    41576L, 41264L, 40951L, 40636L, 40320L, 40002L, 39683L, 39362L,
    39040L, 38716L, 38391L, 38064L, 37736L, 37407L, 37076L, 36744L,
    36410L, 36075L, 35738L, 35401L, 35062L, 34721L, 34380L, 34037L,
    33692L, 33347L, 33000L, 32652L, 32303L, 31952L, 31600L, 31248L,
    30893L, 30538L, 30182L, 29824L, 29466L, 29106L, 28745L, 28383L,
    28020L, 27656L, 27291L, 26925L, 26558L, 26190L, 25821L, 25451L,
    25080L, 24708L, 24335L, 23961L, 23586L, 23210L, 22834L, 22457L,
    22078L, 21699L, 21320L, 20939L, 20557L, 20175L, 19792L, 19409L,
    19024L, 18639L, 18253L, 17867L, 17479L, 17091L, 16703L, 16314L,
    15924L, 15534L, 15143L, 14751L, 14359L, 13966L, 13573L, 13180L,
    12785L, 12391L, 11996L, 11600L, 11204L, 10808L, 10411L, 10014L,
    9616L, 9218L, 8820L, 8421L, 8022L, 7623L, 7224L, 6824L,
    6424L, 6023L, 5623L, 5222L, 4821L, 4420L, 4019L, 3617L,
    3216L, 2814L, 2412L, 2010L, 1608L, 1206L, 804L, 402L,
    0L, -402L, -804L, -1206L, -1608L, -2010L, -2412L, -2814L,
    -3216L, -3617L, -4019L, -4420L, -4821L, -5222L, -5623L, -6023L,
    -6424L, -6824L, -7224L, -7623L, -8022L, -8421L, -8820L, -9218L,
    -9616L, -10014L, -10411L, -10808L, -11204L, -11600L, -11996L, -12391L,
    -12785L, -13180L, -13573L, -13966L, -14359L, -14751L, -15143L, -15534L,
    -15924L, -16314L, -16703L, -17091L, -17479L, -17867L, -18253L, -18639L,
    -19024L, -19409L, -19792L, -20175L, -20557L, -20939L, -21320L, -21699L,
    -22078L, -22457L, -22834L, -23210L, -23586L, -23961L, -24335L, -24708L,
    -25080L, -25451L, -25821L, -26190L, -26558L, -26925L, -27291L, -27656L,
    -28020L, -28383L, -28745L, -29106L, -29466L, -29824L, -30182L, -30538L,
    -30893L, -31248L, -31600L, -31952L, -32303L, -32652L, -33000L, -33347L,
    -33692L, -34037L, -34380L, -34721L, -35062L, -35401L, -35738L, -36075L,
    -36410L, -36744L, -37076L, -37407L, -37736L, -38064L, -38391L, -38716L,
    -39040L, -39362L, -39683L, -40002L, -40320L, -40636L, -40951L, -41264L,
    -41576L, -41886L, -42194L, -42501L, -42806L, -43110L, -43412L, -43713L,
    -44011L, -44308L, -44604L, -44898L, -45190L, -45480L, -45769L, -46056L,
    -46341L, -46624L, -46906L, -47186L, -47464L, -47741L, -48015L, -48288L,
    -48559L, -48828L, -49095L, -49361L, -49624L, -49886L, -50146L, -50404L,
    -50660L, -50914L, -51166L, -51417L, -51665L, -51911L, -52156L, -52398L,
    -52639L, -52878L, -53114L, -53349L, -53581L, -53812L, -54040L, -54267L,
    -54491L, -54714L, -54934L, -55152L, -55368L, -55582L, -55794L, -56004L,
    -56212L, -56418L, -56621L, -56823L, -57022L, -57219L, -57414L, -57607L,
    -57798L, -57986L, -58172L, -58356L, -58538L, -58718L, -58896L, -59071L,
    -59244L, -59415L, -59583L, -59750L, -59914L, -60075L, -60235L, -60392L,
    -60547L, -60700L, -60851L, -60999L, -61145L, -61288L, -61429L, -61568L,
    -61705L, -61839L, -61971L, -62101L, -62228L, -62353L, -62476L, -62596L,
    -62714L, -62830L, -62943L, -63054L, -63162L, -63268L, -63372L, -63473L,
    -63572L, -63668L, -63763L, -63854L, -63944L, -64031L, -64115L, -64197L,
    -64277L, -64354L, -64429L, -64501L, -64571L, -64639L, -64704L, -64766L,
    -64827L, -64884L, -64940L, -64993L, -65043L, -65091L, -65137L, -65180L,
    -65220L, -65259L, -65294L, -65328L, -65358L, -65387L, -65413L, -65436L,
    -65457L, -65476L, -65492L, -65505L, -65516L, -65525L, -65531L, -65535L,
    -65536L, -65535L, -65531L, -65525L, -65516L, -65505L, -65492L, -65476L,
    -65457L, -65436L, -65413L, -65387L, -65358L, -65328L, -65294L, -65259L,
    -65220L, -65180L, -65137L, -65091L, -65043L, -64993L, -64940L, -64884L,
    -64827L, -64766L, -64704L, -64639L, -64571L, -64501L, -64429L, -64354L,
    -64277L, -64197L, -64115L, -64031L, -63944L, -63854L, -63763L, -63668L,
    -63572L, -63473L, -63372L, -63268L, -63162L, -63054L, -62943L, -62830L,
    -62714L, -62596L, -62476L, -62353L, -62228L, -62101L, -61971L, -61839L,
    -61705L, -61568L, -61429L, -61288L, -61145L, -60999L, -60851L, -60700L,
    -60547L, -60392L, -60235L, -60075L, -59914L, -59750L, -59583L, -59415L,
    -59244L, -59071L, -58896L, -58718L, -58538L, -58356L, -58172L, -57986L,
    -57798L, -57607L, -57414L, -57219L, -57022L, -56823L, -56621L, -56418L,
    -56212L, -56004L, -55794L, -55582L, -55368L, -55152L, -54934L, -54714L,
    -54491L, -54267L, -54040L, -53812L, -53581L, -53349L, -53114L, -52878L,
    -52639L, -52398L, -52156L, -51911L, -51665L, -51417L, -51166L, -50914L,
    -50660L, -50404L, -50146L, -49886L, -49624L, -49361L, -49095L, -48828L,
    -48559L, -48288L, -48015L, -47741L, -47464L, -47186L, -46906L, -46624L,
    -46341L, -46056L, -45769L, -45480L, -45190L, -44898L, -44604L, -44308L,
    -44011L, -43713L, -43412L, -43110L, -42806L, -42501L, -42194L, -41886L,
    -41576L, -41264L, -40951L, -40636L, -40320L, -40002L, -39683L, -39362L,
    -39040L, -38716L, -38391L, -38064L, -37736L, -37407L, -37076L, -36744L,
    -36410L, -36075L, -35738L, -35401L, -35062L, -34721L, -34380L, -34037L,
    -33692L, -33347L, -33000L, -32652L, -32303L, -31952L, -31600L, -31248L,
    -30893L, -30538L, -30182L, -29824L, -29466L, -29106L, -28745L, -28383L,
    -28020L, -27656L, -27291L, -26925L, -26558L, -26190L, -25821L, -25451L,
    -25080L, -24708L, -24335L, -23961L, -23586L, -23210L, -22834L, -22457L,
    -22078L, -21699L, -21320L, -20939L, -20557L, -20175L, -19792L, -19409L,
    -19024L, -18639L, -18253L, -17867L, -17479L, -17091L, -16703L, -16314L,
    -15924L, -15534L, -15143L, -14751L, -14359L, -13966L, -13573L, -13180L,
    -12785L, -12391L, -11996L, -11600L, -11204L, -10808L, -10411L, -10014L,
    -9616L, -9218L, -8820L, -8421L, -8022L, -7623L, -7224L, -6824L,
    -6424L, -6023L, -5623L, -5222L, -4821L, -4420L, -4019L, -3617L,
    -3216L, -2814L, -2412L, -2010L, -1608L, -1206L, -804L, -402L
};

fix fsin(fix rad)
{
    /* rad * SINN / 2pi; 162.97 = 1024 / 2pi */
    long idx;
    idx = (long)(fmul(rad, FIX(162.97466)) >> 16);
    return sintab[idx & (SINN - 1)];
}

fix fcos(fix rad) { return fsin(rad + FIX(1.5707963)); }

/* sin with linear interpolation between the table's entries (the duellists' joints) */
fix fsin_fine(fix rad)
{
    fix idx = fmul(rad, FIX(162.97466));
    long i = (long)(idx >> 16);
    fix a = sintab[i & (SINN - 1)], b = sintab[(i + 1) & (SINN - 1)];
    return a + fmul(b - a, idx & 0xFFFF);
}
fix fcos_fine(fix rad) { return fsin_fine(rad + FIX(1.5707963)); }

/* atan2 in radians (a polynomial: within 0.0001 rad) */
fix fatan2(fix y, fix x)
{
    fix ax = fabsx(x), ay = fabsx(y), z, z2, r;
    int swap;
    if (ax == 0 && ay == 0) return 0;
    swap = ay > ax;
    z = swap ? fdiv(ax, ay) : fdiv(ay, ax);
    z2 = fmul(z, z);
    r = fmul(z, FIX(0.9998660) + fmul(z2, FIX(-0.3302995) + fmul(z2, FIX(0.1801410) + fmul(z2, FIX(-0.0851330) + fmul(z2, FIX(0.0208351))))));
    if (swap) r = FIX(1.5707963) - r;
    if (x < 0) r = FIX(3.1415927) - r;
    return y < 0 ? -r : r;
}

/* a decimal number ("-0.35") in 16.16 */
fix parse_fix(const char *s)
{
    long ip = 0, fp = 0, div = 1;
    int neg = 0;
    while (*s == ' ' || *s == '\t') s++;
    if (*s == '-') { neg = 1; s++; }
    else if (*s == '+') s++;
    while (*s >= '0' && *s <= '9') ip = ip * 10 + (*s++ - '0');
    if (*s == '.') {
        s++;
        while (*s >= '0' && *s <= '9' && div < 100000) { fp = fp * 10 + (*s++ - '0'); div *= 10; }
    }
    ip = (ip << 16) + fp * 65536 / div;
    return neg ? -ip : ip;
}
fix fabsx(fix a) { return a < 0 ? -a : a; }
fix fclamp(fix v, fix lo, fix hi) { return v < lo ? lo : v > hi ? hi : v; }
long clampl(long v, long lo, long hi) { return v < lo ? lo : v > hi ? hi : v; }

fix fapproach(fix v, fix target, fix step)
{
    if (v < target) return v + step > target ? target : v + step;
    return v - step < target ? target : v - step;
}

long isqrt(unsigned long v)
{
    unsigned long r = 0, bit = 1UL << 30;
    while (bit > v) bit >>= 2;
    while (bit) {
        if (v >= r + bit) { v -= r + bit; r = (r >> 1) + bit; }
        else r >>= 1;
        bit >>= 2;
    }
    return (long)r;
}

void fdir(fix dx, fix dy, fix dz, fix len, fix *ox, fix *oy, fix *oz)
{
    /* in 8.8 so the squares fit: up to ~127 units a side */
    long x = dx >> 8, y = dy >> 8, z = dz >> 8, l;
    l = isqrt((unsigned long)(x * x + y * y + z * z));
    if (l == 0) { *ox = *oy = 0; *oz = 0; return; }
    *ox = (x * 256 / l) * (len >> 8);
    *oy = (y * 256 / l) * (len >> 8);
    *oz = (z * 256 / l) * (len >> 8);
}

/* ---- random: a 32-bit LCG ---- */

static unsigned long rng_s = 1;
void rng_seed(unsigned long s) { rng_s = s ? s : 1; }
fix rng_unit(void)
{
    rng_s = rng_s * 1664525UL + 1013904223UL;
    return (fix)((rng_s >> 16) & 0xFFFF);
}
fix rng_range(fix lo, fix hi) { return lo + fmul(hi - lo, rng_unit()); }
