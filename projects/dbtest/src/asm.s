; dbt_mix(a, b) = (a << 2) + b : leaf routine so the debugger has assembly to step through.

        AREA    |C$$code|, CODE, READONLY

        EXPORT  dbt_mix
dbt_mix
        MOV     r0, r0, LSL #2          ; a << 2
        ADD     r0, r0, r1              ; + b
        MOV     pc, lr
        END
