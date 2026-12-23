"""A tiny ARM interpreter implementing the emulator surface the debugger needs."""
import struct

from tdo.armdec import decode, encode, mem_access


class FakeCPU:
    frame_count = 0

    def __init__(self, program: dict[int, str], ram_size=0x10000, entry=0x100):
        self.mem = bytearray(ram_size)
        for a, t in program.items():
            struct.pack_into(">I", self.mem, a, encode(t, a, self._labels(program)))
        self.r = [0] * 16
        self.r[15] = entry
        self.r[13] = 0xF000
        self.z = False
        self.bps: set[int] = set()
        self.wps: list[tuple[int, int, str]] = []
        self.halted = False
        self.reason = "none"
        self.watch_addr = None
        self.insns = 0
        self.at_bp_skip = False

    @staticmethod
    def _labels(p):
        return {}

    # --- emulator surface
    def regs(self):
        names = [f"r{i}" for i in range(13)] + ["sp", "lr", "pc"]
        d = dict(zip(names, self.r))
        d["cpsr"] = 0x13 | (0x40000000 if self.z else 0)
        return d

    def read_mem(self, a, n):
        return bytes(self.mem[a:a + n])

    def bp_add(self, a):
        self.bps.add(a)

    def bp_remove(self, a):
        self.bps.discard(a)

    def bp_clear(self):
        self.bps.clear()

    def wp_add(self, a, n, k):
        self.wps.append((a, n, k))

    def wp_clear(self):
        self.wps.clear()

    def wp_remove(self, a, n, k):
        self.wps.remove((a, n, k))

    def _info(self):
        return {"halted": self.halted, "reason": self.reason, "pc": self.r[15],
                "watch_addr": self.watch_addr, "watch_type": None}

    def stepi(self, count=1):
        for _ in range(count):
            self.halted = False
            self._exec()
            self.halted, self.reason = True, "step"
            if self._watch_hit:
                self.reason = "watchpoint"
                break
        return self._info()

    def run_until_stop(self, max_frames=600):
        self.halted = False
        first = True
        for _ in range(100000):
            if not first and self.r[15] in self.bps:
                self.halted, self.reason = True, "breakpoint"
                return self._info()
            first = False
            self._exec()
            if self._watch_hit:
                self.halted, self.reason = True, "watchpoint"
                return self._info()
        self.reason = "none"
        return self._info()

    # --- execution
    _watch_hit = False

    def _exec(self):
        pc = self.r[15]
        w = struct.unpack(">I", self.mem[pc:pc + 4])[0]
        i = decode(w, pc)
        self.insns += 1
        self._watch_hit = False
        self.watch_addr = None
        regs = list(self.r)
        ok = True
        if i.cond == "EQ":
            ok = self.z
        elif i.cond == "NE":
            ok = not self.z
        self.r[15] = pc + 4
        if not ok:
            return
        for a, n, wr in mem_access(w, regs, pc):
            for (wa, wn, k) in self.wps:
                if wa <= a < wa + wn and ((wr and k in ("write", "access")) or (not wr and k in ("read", "access"))):
                    self._watch_hit, self.watch_addr = True, a
        m = i.mnem
        if i.kind == "b":
            if i.is_call:
                self.r[14] = pc + 4
            self.r[15] = i.target
        elif m.startswith("STMFD"):
            lst = [k for k in range(16) if w & (1 << k)]
            for k in reversed(lst):
                self.r[13] -= 4
                struct.pack_into(">I", self.mem, self.r[13], self.r[k])
        elif m.startswith("LDMFD"):
            for k in [k for k in range(16) if w & (1 << k)]:
                self.r[k] = struct.unpack(">I", self.mem[self.r[13]:self.r[13] + 4])[0]
                self.r[13] += 4
        elif m.startswith("MOV") and i.kind == "dp":
            rd = (w >> 12) & 15
            self.r[rd] = (w & 0xFF) if (w >> 25) & 1 else self.r[w & 15]
        elif m.startswith(("SUB", "ADD")) and (w >> 25) & 1:
            rd, rn = (w >> 12) & 15, (w >> 16) & 15
            v = w & 0xFF
            self.r[rd] = (self.r[rn] + (v if m.startswith("ADD") else -v)) & 0xFFFFFFFF
        elif m.startswith("CMP"):
            self.z = self.r[(w >> 16) & 15] == (w & 0xFF)
        elif m.startswith("STR"):
            rd, rn = (w >> 12) & 15, (w >> 16) & 15
            struct.pack_into(">I", self.mem, self.r[rn] + (w & 0xFFF), self.r[rd])
        elif m.startswith("LDR"):
            rd, rn = (w >> 12) & 15, (w >> 16) & 15
            self.r[rd] = struct.unpack(">I", self.mem[self.r[rn] + (w & 0xFFF):][:4])[0]
