"""Minimal stand-in for the emulator: guest RAM is a bytearray."""
import struct


class FakeEmu:
    frame_count = 1000

    def __init__(self, size=0x300000):
        self.ram = bytearray(size)

    def read_mem(self, addr, n):
        return bytes(self.ram[addr:addr + n])

    def w32(self, addr, v):
        struct.pack_into(">I", self.ram, addr, v)

    def w8(self, addr, v):
        self.ram[addr] = v

    def put(self, addr, data):
        self.ram[addr:addr + len(data)] = data
