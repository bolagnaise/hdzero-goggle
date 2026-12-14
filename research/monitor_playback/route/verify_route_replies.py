"""Replay USB route readback and receiver control writes on the unpacked monitor FPGA."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from replay_usb_settings import OUTPUT_ENABLE_BAR, SCL, SDA, SettingsBus, load_model, netlist


SELECTOR = "R14C49_Q2"
LCD_GATE = "R14C43_Q4"
LATCHES = (SELECTOR, LCD_GATE)
RECEIVER_SDA = "R24C56_F0"
RECEIVER_SCL = "R24C56_Q0"
RECEIVER_PORT = (RECEIVER_SDA, RECEIVER_SCL)
USB_PORT = (SDA, SCL)
USB_DEVICE = 0x65
ROUTE_REPLY = 0x8D
ACKS = [True, True, True]


def assert_reply(reply, expected):
    if reply != {"acks": ACKS, "value": expected}:
        raise ValueError(f"Expected {expected:#04x}, got {reply}")



class DualBusModel(netlist.Model):
    """Use one state vector for both modeled I2C ports."""

    def reset(self):
        super().reset()
        self.drives = (False, False)
        self.port = 0

    def select(self, port):
        self.port = port

    def tick(self, sda, scl, label, clocks=8):
        ports = (RECEIVER_PORT, USB_PORT)
        for index, (_, clock) in enumerate(ports):
            self.extern[clock] = scl if index == self.port else 1
        for cycle in range(clocks):
            for index, (data, _) in enumerate(ports):
                level = sda if index == self.port else 1
                self.extern[data] = int(level and not self.drives[index])
            self.state, (commit, selector, gate, receiver_oe, usb_oe) = self.step(
                self.state, self.extern
            )
            self.drives = (not receiver_oe, not usb_oe)
            if commit:
                self.events.append((self.t, label, selector, gate))
            if cycle == clocks - 1 and scl:
                self.ack_levels.append((label, self.extern[ports[self.port][0]]))
            self.t += 1


def replay_writes(candidate):
    load_model(candidate, shift_link=True, fold_tied_inputs=True)
    if not all(latch in netlist.regs for latch in LATCHES):
        raise ValueError("The USB reply misses a clocked latch in the candidate")
    netlist.outputs = [netlist.visit(node) for node in
                       (*netlist.SELECTED_NETS, OUTPUT_ENABLE_BAR)]
    cases = []
    # Exercise each latch level, a write to the other register and a write
    # on the wrong slave while the previous latch levels are held.
    sequence = ((0x64, 0x8D, 0x00, 0x00), (0x64, 0x8D, 0x10, 0x10),
                (0x64, 0x8D, 0x11, 0x11), (0x64, 0x20, 0x00, 0x11),
                (0x65, 0x8D, 0x00, 0x11), (0x64, 0x8D, 0x01, 0x01),
                (0x64, 0x8D, 0x02, 0x02), (0x64, 0x8D, 0xA5, 0xA5),
                (0x64, 0x8D, 0x5A, 0x5A))
    for clocks in (6, 8, 16):
        for restart in (False, True):
            bus = SettingsBus(clocks)
            bus.model = DualBusModel((0, 0))
            for address, register, value, expected in sequence:
                bus.model.select(0)
                event_count = len(bus.model.events)
                bus.model.packet(address, register, value, clocks)
                wrote_latches = address == 0x64 and register == 0x8D
                if len(bus.model.events) - event_count != int(wrote_latches):
                    raise ValueError("Receiver commit count changed")
                bus.model.select(1)
                reply = bus.read(USB_DEVICE, ROUTE_REPLY, repeated_start=restart, cold_start=False)
                assert_reply({**reply, "value": reply["value"] & 0x11}, expected & 0x11)
                assert_reply(bus.read(USB_DEVICE, 0xFF, repeated_start=restart, cold_start=False), 0x2C)
                latches = dict(zip(bus.model.order, bus.model.state))
                selector, gate = expected & 1, (expected >> 4) & 1
                if (latches[SELECTOR], latches[LCD_GATE]) != (selector, gate):
                    raise ValueError("Native reply does not match the two clocked control latches")
                cases.append({"clocks": clocks, "repeated_start": restart,
                              "receiver_write": [address, register, value], "usb_reply": reply["value"],
                              "selector": selector, "lcd_gate": gate})
    return {
        "usb_address": "0x65", "usb_register": "0x8d",
        "selector_net": SELECTOR, "selector_bit": 0, "lcd_gate_net": LCD_GATE, "lcd_gate_bit": 4,
        "receiver_write_cases": cases,
        "limits": "The replay uses inferred aliases and a shared sample clock for both I2C ports.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlists", type=Path, nargs="+")
    args = parser.parse_args()
    reports = {}
    for path in args.netlists:
        reports[path.name] = {
            "unpacked_verilog_sha256": sha256(path.read_bytes()).hexdigest(),
            **replay_writes(path),
        }
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
