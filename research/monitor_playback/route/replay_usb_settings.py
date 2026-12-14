"""Replay read-only transactions on the monitor's second FPGA I2C slave."""

import replay_register as netlist


SDA = "R22C56_Q0"
SCL = "R22C56_F0"
OUTPUT_ENABLE_BAR = "R22C56_D5"
UNRESOLVED_SHIFT_LINK = "R7C54_LB51"
SHIFT_PREDECESSOR = "R18C49_Q4"


class SettingsBus:
    def __init__(self, clocks):
        self.clocks = clocks
        self.model = netlist.Model((0, 0))

    def tick(self, sda, scl, clocks=None):
        self.model.tick(sda, scl, None, clocks or self.clocks)

    def send(self, byte):
        for shift in range(7, -1, -1):
            level = (byte >> shift) & 1
            self.tick(level, 0)
            self.tick(level, 1)
        self.tick(1, 0)
        self.tick(1, 1)
        return self.model.ack_levels[-1][1] == 0

    def stop(self):
        self.tick(0, 0)
        self.tick(0, 1)
        self.tick(1, 1, 25)

    def read(self, address, register, *, repeated_start=True, cold_start=True):
        if cold_start:
            self.model.reset()
        self.tick(1, 1, 48)
        self.tick(0, 1)
        acks = [self.send(address << 1), self.send(register)]
        if repeated_start:
            self.tick(1, 0)
            self.tick(1, 1)
        else:
            self.stop()
        self.tick(0, 1)
        acks.append(self.send((address << 1) | 1))
        value = 0
        for _ in range(8):
            self.tick(1, 0)
            self.tick(1, 1)
            value = (value << 1) | self.model.ack_levels[-1][1]
        self.tick(1, 0)
        self.tick(1, 1)
        self.stop()
        return {"acks": acks, "value": value}


def fold_tied_lut_inputs():
    """Remove dependence on truth-table rows excluded by wired constants."""
    for kind, cell, pins in netlist.drivers.values():
        if kind != "LUT4":
            continue
        mask = 0
        levels = 0
        for index in range(4):
            node = pins[f"I{index}"].lstrip("`")
            seen = set()
            while node in netlist.aliases and node not in seen:
                seen.add(node)
                node = netlist.aliases[node].lstrip("`")
            if node in ("VSS", "VCC"):
                mask |= 1 << index
                levels |= int(node == "VCC") << index
        if mask:
            truth = netlist.tables[cell]
            netlist.tables[cell] = sum(
                ((truth >> ((row & ~mask) | levels)) & 1) << row
                for row in range(16)
            )


def load_model(path, shift_link, *, fold_tied_inputs=False):
    netlist.aliases, netlist.tables, netlist.drivers = netlist.parse(path)
    assert netlist.canon("R22C56_D1") == "VSS"
    assert UNRESOLVED_SHIFT_LINK not in netlist.aliases
    if shift_link:
        netlist.aliases[UNRESOLVED_SHIFT_LINK] = SHIFT_PREDECESSOR
    if fold_tied_inputs:
        fold_tied_lut_inputs()
    netlist.func.clear()
    netlist.regs.clear()
    netlist.leaves.clear()
    netlist.PINS = (SDA, SCL)
    netlist.outputs = ["VSS", "VSS", "VSS", netlist.visit(OUTPUT_ENABLE_BAR)]
