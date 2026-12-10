/* tools/fightcheck.c: the debug log, on the host */
#define AB_I(fmt, s) (fight_verbose ? fprintf(stderr, "NC: %s\n", s) : 0)
extern int fight_verbose;
