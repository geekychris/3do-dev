/*
  dbtest - small deterministic program for the DevBench debugger tests

  Exercises what the debugger UI needs: a global counter bumped once per frame, recursive fact()
  (step over / step out / call stack), a function-pointer call, a global struct array (watch /
  memory viewer), and an assembly leaf routine (dbt_mix, src/asm.s). Everything is a pure
  function of the frame count, so replays and reverse-stepping are reproducible.

  Log lines:  dbtest: ready  /  dbtest: tick N counter=C fact=F mix=M
*/
#include "debug.h"
#include "displayutils.h"
#include "graphics.h"
#include "types.h"

#include "tdo.h"

struct DbtItem
{
  s32 id;
  s32 value;
};

extern s32 dbt_mix(s32 a_, s32 b_);       /* asm.s: (a << 2) + b */

s32 dbt_counter = 0;                      /* bumped once per frame */
s32 dbt_last_fact = 0;
struct DbtItem dbt_items[4];

static s32 apply(s32 (*fn_)(s32), s32 v_);

s32
fact(s32 n_)
{
  if(n_ <= 1)
    return 1;
  return n_ * fact(n_ - 1);
}

static
s32
twice(s32 v_)
{
  return v_ * 2;
}

static
s32
apply(s32 (*fn_)(s32), s32 v_)
{
  return fn_(v_);
}

int
main(void)
{
  ScreenContext sc;
  Item vbl;
  s32 screen = 0;
  s32 i;
  s32 mix = 0;

  if(OpenGraphicsFolio() < 0 || CreateBasicDisplay(&sc, DI_TYPE_DEFAULT, 2) < 0)
    {
      kprintf("dbtest: init failed\n");
      return 1;
    }
  vbl = GetVBLIOReq();

  for(i = 0; i < 4; i++)
    {
      dbt_items[i].id = i;
      dbt_items[i].value = i * 100;
    }
  tdo_log("dbtest: ready\n");

  for(;;)
    {
      dbt_counter++;
      dbt_last_fact = fact((dbt_counter % 6) + 1);
      mix = dbt_mix(dbt_counter, apply(twice, dbt_last_fact));
      dbt_items[dbt_counter & 3].value = mix;
      if((dbt_counter % 30) == 0)
        tdo_log("dbtest: tick %d counter=%d fact=%d mix=%d\n", dbt_counter, dbt_counter, dbt_last_fact, mix);
      DisplayScreen(sc.sc_Screens[screen], 0);
      screen = !screen;
      WaitVBL(vbl, 1);
    }
}
