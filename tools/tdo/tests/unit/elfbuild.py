"""Build a tiny synthetic big-endian 32-bit ELF with DWARF 2 sections for parser tests."""
import struct


def uleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def sleb(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if (v == 0 and not b & 0x40) or (v == -1 and b & 0x40):
            out.append(b)
            return bytes(out)
        out.append(b | 0x80)


def line_section(addr=0x1000, files=("main.c",)):
    prog = b"\x00\x05\x02" + struct.pack(">I", addr)            # set_address
    prog += b"\x03" + sleb(9) + b"\x01"                         # line 10, copy
    prog += b"\x02" + uleb(2) + b"\x03" + sleb(2) + b"\x01"     # +8 bytes, line 12
    prog += b"\x02" + uleb(3) + b"\x00\x01\x01"                 # +12, end_sequence
    hdr = bytes([4, 1, 251 & 0xFF, 14, 10]) + bytes([0, 1, 1, 1, 1, 0, 0, 0, 1])
    # min_inst=4 default_is_stmt=1 line_base=-5 line_range=14 opcode_base=10 ; oplens for 9 opcodes
    hdr += b"\x00"                                             # no include dirs
    for f in files:
        hdr += f.encode() + b"\0\0\0\0"
    hdr += b"\x00"
    body = struct.pack(">H", 2) + struct.pack(">I", len(hdr)) + hdr + prog
    return struct.pack(">I", len(body)) + body


def info_sections(stmt_form=0x06, funcs=(("main", 0x1000, 0x1008), ("fact", 0x1008, 0x1014)),
                  gvars=(("counter", 0x20000),)):
    abbrev = (uleb(1) + uleb(0x11) + b"\x01" +
              uleb(0x03) + uleb(0x08) + uleb(0x1B) + uleb(0x08) + uleb(0x10) + uleb(stmt_form) + b"\0\0" +
              uleb(2) + uleb(0x2E) + b"\x00" + uleb(0x03) + uleb(0x08) + uleb(0x11) + uleb(0x01) +
              uleb(0x12) + uleb(0x01) + b"\0\0" +
              uleb(3) + uleb(0x34) + b"\x00" + uleb(0x03) + uleb(0x08) + uleb(0x02) + uleb(0x0A) + b"\0\0" +
              b"\0")
    dies = uleb(1) + b"main.c\0" + b"/proj\0" + struct.pack(">I", 0)
    for n, lo, hi in funcs:
        dies += uleb(2) + n.encode() + b"\0" + struct.pack(">II", lo, hi)
    for n, a in gvars:
        dies += uleb(3) + n.encode() + b"\0" + b"\x05\x03" + struct.pack(">I", a)
    dies += b"\0"
    body = struct.pack(">H", 2) + struct.pack(">I", 0) + b"\x04" + dies
    return abbrev, struct.pack(">I", len(body)) + body


def build_elf(sections: dict[str, bytes]) -> bytes:
    names = b"\0"
    offs = {}
    for n in list(sections) + [".shstrtab"]:
        offs[n] = len(names)
        names += n.encode() + b"\0"
    data = bytearray(b"\0" * 0x34)
    pos = {}
    for n, b in list(sections.items()) + [(".shstrtab", names)]:
        pos[n] = (len(data), len(b))
        data += b
    while len(data) % 4:
        data += b"\0"
    shoff = len(data)
    data += b"\0" * 40
    for n in list(sections) + [".shstrtab"]:
        o, l = pos[n]
        data += struct.pack(">10I", offs[n], 3 if n == ".shstrtab" else 1, 0, 0, o, l, 0, 0, 1, 0)
    n_sec = len(sections) + 2
    data[0:16] = b"\x7fELF\x01\x02\x01" + b"\0" * 9
    struct.pack_into(">HHI", data, 16, 2, 40, 1)
    struct.pack_into(">I", data, 0x20, shoff)
    struct.pack_into(">HHHHHH", data, 0x28, 0x34, 0, 0, 40, n_sec, n_sec - 1)
    return bytes(data)


def symtab_sections(symbols):
    """.symtab/.strtab (big-endian) defining FUNC symbols name -> value."""
    names, ent = b"\0", b"\0" * 16
    for n, v in symbols.items():
        ent += struct.pack(">IIIBBH", len(names), v, 0, 0x12, 0, 1)
        names += n.encode() + b"\0"
    return {".symtab": ent, ".strtab": names}


def sample_elf(stmt_form=0x06):
    ab, info = info_sections(stmt_form)
    return build_elf({".debug_abbrev": ab, ".debug_info": info, ".debug_line": line_section()})


def unrelocated_elf(base=0x49c):
    """Debug sections as armlink may leave them: function low_pc and line rows relative to the
    object (start at 0) while .symtab holds the linked addresses (base + offset)."""
    ab, info = info_sections(funcs=(("main", 0, 8), ("fact", 8, 0x14)))
    secs = {".debug_abbrev": ab, ".debug_info": info, ".debug_line": line_section(addr=0)}
    secs.update(symtab_sections({"main": base, "fact": base + 8}))
    return build_elf(secs)
