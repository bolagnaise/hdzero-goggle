"""Capture the USB route byte and lane data from a fresh cold boot."""

import argparse
from pathlib import Path
from subprocess import check_output
from time import monotonic, sleep
import json
import plistlib

from ch341_readback import LibusbPort, RELEASE, selector_packet, usb_lock
from capture_usb_video_lanes import capture
from read_monitor_i2c_macos import I2C_100_KHZ, read_register


def session_ids():
    def find(nodes):
        for node in [nodes] if isinstance(nodes, dict) else nodes:
            if (node.get('idVendor'), node.get('idProduct')) == (0x1a86, 0x5512):
                yield node['sessionID']
            yield from find(node.get('IORegistryEntryChildren', []))

    return set(find(plistlib.loads(check_output(['ioreg','-a','-l','-p','IOUSB']))))


def wait_for_fpga():
    deadline = monotonic() + 35
    last_error = None
    port = LibusbPort()
    try:
        while monotonic() < deadline:
            try:
                if not port.claimed:
                    port.open()
                    port.write(selector_packet(RELEASE))
                    port.write(I2C_100_KHZ)
                if read_register(port, 0xFF) == 0x2C:
                    return
            except OSError as exc:
                last_error = exc
                port.close()
            sleep(0.018)
    finally:
        port.close()
    raise TimeoutError(f'FPGA did not become ready in 35 seconds. Last USB error: {last_error}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--sd', required=True, choices=('in','out'))
    parser.add_argument('--accept-present', action='store_true', help='Capture an already-running boot')
    args = parser.parse_args()
    if args.output.exists() or args.output.with_suffix(".partial").exists():
        parser.error("choose a new output file for each run")
    old = set() if args.accept_present else session_ids()
    print(f'Route-state capture armed, SD {args.sd}. Previously attached bridges: {len(old)}.',flush=True)
    deadline = monotonic() + 600
    while monotonic() < deadline:
        present = session_ids()
        new = present - old
        if len(present) > 1:
            raise RuntimeError('More than one monitor bridge')
        if new:
            break
        sleep(0.085)
    else:
        raise TimeoutError('No new monitor USB session')
    seen = monotonic()
    with usb_lock():
        wait_for_fpga()
        ready = monotonic()
        print(f'FPGA ready in {ready-seen:.3f}s. Capturing for 45 seconds.',flush=True)
        data = capture(LibusbPort(), 1, duration=45, random_delay=0.0015, include_route_state=True)
    if session_ids() != new:
        raise RuntimeError("USB session changed during capture")
    data.update(accepted_present=args.accept_present, usb_session=next(iter(new)), sd_card=args.sd, rf_mode='RF AUTO',
                seconds_from_usb_seen_to_fpga_ready=round(ready-seen,6))
    temp = args.output.with_suffix('.partial')
    temp.write_text(json.dumps(data,indent=2)+'\n')
    temp.replace(args.output)
    print(f"Capture complete: {data['rounds']} rounds, route {data['route_state']['counts']}",flush=True)


if __name__ == '__main__':
    main()
