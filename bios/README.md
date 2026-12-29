# BIOS ROMs

`./scripts/fetch-bios.sh` downloads these from 3dodev.com and checks their MD5s.
They are copyrighted firmware and are not committed to this repo. To use your
own dumps instead, drop them here with the same file names (or set
`TDO_BIOS_DIR`).

| File | Console | MD5 |
|---|---|---|
| panafz10.bin | Panasonic FZ-10 (U), default | 51f2f43ae2f3508a14d9f56597e2d3ce |
| panafz1.bin | Panasonic FZ-1 (U) | f47264dd47fe30f73ab3c010015c155b |
| panafz10-norsa.bin | FZ-10, RSA check disabled (runs unsigned discs) | 1477bda80dc33731a65468c1f5bcbee9 |

## Walkthrough replay tests

`tools/tdo/tests/gated` replays every `projects/<game>/walkthrough.inputs`. Each
replay needs `panafz10.bin` (set `TDO_BIOS_DIR` to the directory holding it if it
is not here), the built Opera core (`./setup.sh`) and the game's ISO
(`./3do build <game>`). Without them the test skips and says what it needs; set
`TDO_REQUIRE_ROMS=1` to make that a failure.
