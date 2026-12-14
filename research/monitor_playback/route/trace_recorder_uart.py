"""Replay the Monitor type-2 source message on two known local SSC8339D images.

Offline only. Run ARM code through the UART queue, decoder, response and
two separately invoked timer paths. Model driver calls and media services.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from trace_bit1 import receiver

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R7,
)

IMAGES = {
    "stock": "ccae315a799a3f9ebc46ef0516585361a9b3daea7c0b6331eaba151220db80b9",
    "observer": "aeb54b7c7dbcd8f6161a51387aa6a571414e3ba370ae8a6ae752762939d9f05c",
}
BASE, STACK, END = 0x1fffb000, 0x207fe000, 0x207ff000
BUFFER, CONFIG = 0x20700000, 0x20701000
REQUEST, RECORDING, MEDIA_MODE = 0x20434ded, 0x20434dad, 0x20429efd
UI_STATE, TABLE = 0x2064f59c, 0x20432da4
PARSER, RECORD_TIMER, IDLE_TIMER = 0x2007f954, 0x2007dfb4, 0x2023fad0
START, STOP, DISPATCH = 0x2007dc94, 0x2007de5c, 0x20022d60
ACK = "3e 01 02 03"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def direct_references(data):
    """Find aligned literal addresses and immediate ARM loads of those pointers."""
    words = dict()
    literals = []
    for i, (v,) in enumerate(struct.iter_unpack("<I", memoryview(data)[:len(data) & ~3])):
        pc = BASE + 4 * i
        if v == REQUEST:
            literals.append(pc)
        if v & 0x0f7f0000 == 0x051f0000:
            words[pc] = pc + 8 + (1 if v & 0x800000 else -1) * (v & 4095)
    matches = {hex(pc): hex(addr) for pc, addr in words.items() if addr in literals}
    check(len(literals) == 4 and set(matches) ==
          {"0x2007dcc0", "0x2007defc", "0x2007fad4", "0x2023fad0"}, "Review flag references")
    return matches


def frame(flag):
    return bytes((0x3c, 2, 2, flag, 2 ^ 2 ^ flag))


class Recorder:
    def __init__(self, image):
        self.cpu = cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.mem_map(0x1fff0000, 0x900000)
        cpu.mem_write(BASE, image)
        self.replies, self.modes, self.events, self.writes = [], [], [], []
        self.handlers = {}
        self.log = []
        self.file_type = 2
        self.services = {0x2001d5c8: 0, 0x2021af64: 0}
        cpu.hook_add(UC_HOOK_CODE, self.hook)
        cpu.hook_add(UC_HOOK_MEM_WRITE, self.write)
        # Execute the driver config copy, stopping before pin and peripheral setup.
        self.run(0x2007f8d0, until=0x2021a860)
        self.port = self.word(0x2021aaa8) + 3 * 0x134
        self.callback = self.word(self.port + 0x120)
        check(self.callback == 0x2007f8c8, "Unexpected RX callback")

    def write(self, cpu, access, addr, size, value, _):
        if addr <= REQUEST < addr + size:
            self.writes.append([hex(cpu.reg_read(UC_ARM_REG_PC)), value])

    def byte(self, addr):
        return self.cpu.mem_read(addr, 1)[0]

    def word(self, addr):
        return int.from_bytes(self.cpu.mem_read(addr, 4), "little")

    def put(self, addr, value):
        self.cpu.mem_write(addr, bytes([value]))

    def hook(self, cpu, pc, size, _):
        if pc in (START, STOP, 0x2007e160, 0x2007e06c, 0x2007e078, 0x2007d534, 0x2007dea0,
                  0x2007dc98, 0x2007e0f8, 0x20077410, 0x2007facc):
            self.events.append(hex(pc))
        r0, r1, r2 = (cpu.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if pc == 0x2021a80c:
            check(r0 == self.byte(r1) == 3, "Wrong UART port")
            return
        elif pc == 0x2021aad0:
            check(r0 == 3 and r2 in (4, 5), "Wrong TX port or length")
            self.replies.append(bytes(cpu.mem_read(r1, r2)).hex(" "))
            result = 0
        elif pc == 0x20023980:
            self.handlers[r2] = r0
            result = 7
        elif pc == DISPATCH:
            self.modes.append(hex(r0))
            result = 1  # Accept a request without running a decoder or display.
        elif pc in (0x2007e288, 0x2007e348):
            self.log.append([r0, r1])
            result = 1
        elif pc == 0x200289d4:
            self.put(r1, self.file_type)
            result = 1
        elif pc in self.services:
            result = self.services[pc]
        else:
            return
        cpu.reg_write(UC_ARM_REG_R0, result)
        cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

    def run(self, start, args=(), until=END):
        cpu = self.cpu
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args):
            cpu.reg_write(reg, value)
        cpu.reg_write(UC_ARM_REG_SP, STACK)
        cpu.reg_write(UC_ARM_REG_LR, END)
        cpu.emu_start(start, until, count=12000)
        check(cpu.reg_read(UC_ARM_REG_PC) == until, f"Did not finish {start:#x}")
        if until == END:
            check(cpu.reg_read(UC_ARM_REG_SP) == STACK, f"Stack mismatch at {start:#x}")
        return cpu.reg_read(UC_ARM_REG_R0)

    def feed(self, chunk):
        # Inject just the data register. Run the ISR's single-byte delivery
        # and its actual callback once per byte before polling the parser.
        for value in chunk:
            self.cpu.mem_write(BUFFER, struct.pack("<I", value))
            self.cpu.reg_write(UC_ARM_REG_R3, BUFFER)
            self.cpu.reg_write(UC_ARM_REG_R4, 3)
            self.cpu.reg_write(UC_ARM_REG_R7, self.port)
            self.run(0x2021a45c, until=0x2021a480)
        return self.run(PARSER)

    def timers(self):
        # Stand in for storage, clock, UI notifications and configuration.
        self.services.update(dict.fromkeys((
            0x2007c69c, 0x2007c704, 0x2007ca08, 0x20028a30, 0x20028a34,
            0x20055694, 0x20055698, 0x20038074, 0x2003bc48, 0x200385f8,
            0x20039038, 0x20039104, 0x2003915c, 0x20028a28, 0x2003b994,
            0x200d82d8, 0x2005eac8, 0x20077640, 0x20082c28, 0x2007aacc,
            0x2001ea00, 0x2006cad0, 0x20076da0, 0x200876e8, 0x20074cf4,
            0x20020448, 0x2007c918, 0x2003ca28, 0x2003ca6c, 0x20075d74,
            0x2005b960, 0x2005f020, 0x2005f034, 0x20039af8, 0x2001ea8c,
            0x20023984, 0x20076d18, 0x20077660,
            0x20082d48, 0x200219a8, 0x20021930, 0x20028954,
        ), 1))
        self.services.update(dict.fromkeys((
            0x2007ac1c, 0x2008babc, 0x2003ad60, 0x20075de0, 0x2005c020,
            0x20075c4c, 0x20039f50, 0x20039ef8, 0x2003e758, 0x2005b864,
        ), 0))
        self.services[0x20074cb4] = CONFIG
        self.put(CONFIG + 0xd, 1)  # Skip optional extra 0x63 transition.
        self.put(0x20429cf4, 0)
        self.cpu.mem_write(0x20351bb0, bytes(4))  # SD status != 1
        for addr in (0x20351bac, 0x20351bc0):
            self.cpu.mem_write(addr, b"\xff" * 4)
        self.run(0x2007c798, (200,))
        self.run(0x2023fc1c, (200,))
        check(self.handlers == {IDLE_TIMER: 200, RECORD_TIMER: 200}, "Timer registration")
        # Invoke callbacks independently. Real timers need not be active together.
        self.run(0x20076dd8)
        self.run(0x2007779c, until=0x20077874)
        check(self.word(TABLE + 0x14) == 0x2007d534 and
              self.word(TABLE + 0x1c4) == 0x2023fcc4, "Unexpected UI handlers")


def check_sender(path):
    receiver(path, public=False)
    code = path.read_bytes()
    # Check the second sender and the corresponding type-4 poll/reply.
    for offset, pattern in (
        (0x8d02, "9008a9 7401 f0 9008aa 7404 f0 9008a2 03 f0 9008a9 75f000 028c61"),
        (0x8da6, "bc0317"), (0x8dc0, "bc0417"), (0x8dd5, "90089f f0 22 bcff15"),
        (0x8df2, "bc0106 9008a1 7401 f0 22"), (0x8e42, "bf3eb7"),
        (0x8e84, "b50609 9008b6 75f000 128d78"), (0x8ebf, "128d02"),
        (0x8f0a, "128e98 128dfc 028ec5"),
        (0x8ec5, "90089f e0 ff 9008fc e0 fe b50702 8021 9008fc ef f0 90089f e0 ff "
                 "bf030e 900761 e0 6008 758201 128d1c 8006 758200 128d1c"),
    ):
        check(code.startswith(bytes.fromhex(pattern), offset), f"Unexpected MCU code at {offset:#x}")
    return {"source_command": [frame(i).hex(" ") for i in (0, 1)],
            "source_calls": ["0x620a", "0x6216"], "status_calls": ["0x8eea", "0x8ef2"],
            "status_query": "3c 01 04 05"}


def protocol(image):
    t = Recorder(image)
    for value in range(256):
        t.feed(frame(value))
        check(t.byte(REQUEST) == value, "Payload mismatch")
    check(t.replies == [ACK] * 256 and t.writes == [["0x2007fad8", i] for i in range(256)]
          and not t.modes, "Unexpected request, reply or dispatch")

    for split in range(1, 5):
        t = Recorder(image)
        t.put(REQUEST, 85)
        t.feed(frame(1)[:split])
        check(t.byte(REQUEST) == 85 and not t.writes and not t.replies, "Partial frame accepted")
        t.feed(frame(1)[split:])
        check(t.writes == [["0x2007fad8", 1]] and t.replies == [ACK], "Split frame lost")

    t = Recorder(image)
    t.put(REQUEST, 85)
    t.feed(bytes.fromhex("3c 02 02 01 00"))
    check(t.byte(REQUEST) == 85 and not t.writes and not t.replies, "Bad XOR accepted")
    t.feed(frame(1) + frame(0))
    check(t.byte(REQUEST) == 1 and t.replies == [ACK], "First poll")
    t.run(PARSER)
    check(t.byte(REQUEST) == 0 and t.replies == [ACK, ACK] and
          t.writes == [["0x2007fad8", 1], ["0x2007fad8", 0]], "Second poll")

    status = []
    for initial, field, expected in ((1, 76799, 1), (1, 76800, 3), (0, 76800, 2)):
        t = Recorder(image)
        t.services[0x20020f94] = 1  # Synthetic filesystem statistics.
        t.cpu.mem_write(0x2061eb90, struct.pack("<I", field))
        t.cpu.mem_write(0x20351bb0, struct.pack("<I", initial))
        t.feed(bytes.fromhex("3c 01 04 05"))
        reply = bytes((0x3e, 2, 4, expected, 2 ^ 4 ^ expected)).hex(" ")
        check(t.replies == [reply] and not t.writes and not t.modes, "Status reply mismatch")
        status.append(dict(initial=initial, field=field, reply=t.replies[0]))
    return dict(uart=3, callback=hex(t.callback), parser=hex(PARSER), flag=hex(REQUEST),
                payloads=256, ack=ACK, split_positions=4, bad_xor_rejected=True,
                consecutive_flags=[1, 0], parser_dispatches=[], status=status)


SD_CALL = 0x2007f624


def simulate(image, observer):
    cases = {}

    def run(name, entry, flag, recording, mode, expected, *, file_type=2, storage=1, index=1):
        t = Recorder(image)
        t.put(REQUEST, 85)
        t.feed(frame(flag))
        check(t.writes == [["0x2007fad8", flag]] and t.replies == [ACK] and not t.modes, name)
        t.timers()
        ui = 0x1c if entry == IDLE_TIMER else 1
        t.put(UI_STATE, ui)
        t.put(RECORDING, recording)
        t.put(MEDIA_MODE, mode)
        t.file_type = file_type
        t.services[0x200219a8] = storage
        t.services[0x20028954] = index
        check(not t.modes and t.byte(REQUEST) == flag, "Setup changed state")
        # Enter the SD call site only, without assuming which event led there.
        t.run(entry, until=entry + 4 if entry == SD_CALL else END)
        check(t.modes == list(map(hex, expected)), f"{name}: {t.modes}")
        if 0x40 in expected:
            check(t.log == [[70, 0], [71, 64], [7, 1]], f"Unexpected probe log {t.log}")
        cases[name] = dict(entry=hex(entry), ui=hex(ui), flag=flag, recording=recording, mode=hex(mode),
                           file_type=file_type, storage_check=storage, index_set=index,
                           writes=t.writes, events=t.events, requests=t.modes, log=t.log,
                           final_ui=hex(t.byte(UI_STATE)), final_flag=t.byte(REQUEST), final_recording=t.byte(RECORDING))

    run("start", RECORD_TIMER, 1, 0, 0x62, [0x60])
    run("stop", RECORD_TIMER, 0, 1, 0x60, [0x62, 0])
    run("conflicting_record_state", RECORD_TIMER, 0, 1, 0x40, [0x62, 0])
    run("keep_recording", RECORD_TIMER, 1, 1, 0x60, [])
    run("stay_stopped", RECORD_TIMER, 0, 0, 0x62, [])
    run("failed_storage_check", RECORD_TIMER, 1, 0, 0x62, [], storage=0)
    run("during_playback", RECORD_TIMER, 1, 0, 0x40, [] if observer else [0x60])
    run("zero_during_playback", RECORD_TIMER, 0, 0, 0x40, [])
    autoplay = [0x62, 0, 0x40] if observer else [0x62]
    run("idle_zero", IDLE_TIMER, 0, 0, 0, [])
    run("idle_one", IDLE_TIMER, 1, 0, 0, autoplay)
    run("idle_recording", IDLE_TIMER, 1, 1, 0, [0x62])
    run("idle_bad_type", IDLE_TIMER, 1, 0, 0, [0x62], file_type=1)
    run("idle_index_failure", IDLE_TIMER, 1, 0, 0, [0x62], index=0)
    run("sd_zero", SD_CALL, 0, 0, 0, autoplay)
    run("sd_one", SD_CALL, 1, 0, 0, autoplay)
    run("sd_index_failure", SD_CALL, 0, 0, 0, [0x62], index=0)
    check(cases["failed_storage_check"]["writes"][-1] == ["0x2007dcc4", 0], "Flag reset")
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("receiver", *IMAGES):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    result = {"receiver": check_sender(args.receiver), "images": {}}
    for name, digest in IMAGES.items():
        data = getattr(args, name).read_bytes()
        check(sha256(data).hexdigest() == digest, f"Unexpected {name} recorder image")
        result["images"][name] = dict(sha256=digest, literal_loads=direct_references(data),
                                      protocol=protocol(data), cases=simulate(data, name == "observer"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
