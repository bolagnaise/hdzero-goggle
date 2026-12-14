"""Minimal macOS CH341 transport for the HDZ3581 readback tools."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
from pathlib import Path


VID = 0x1A86
PID = 0x5512
OUT_ENDPOINT = 0x02
IN_ENDPOINT = 0x82
RELEASE = 0xC200
USB_LOCK = Path(__file__).resolve().parent / ".usb.lock"


def selector_packet(value: int) -> bytes:
    """CH341SetOutput(0, 3, 0xFF00, value), firmware-version >= 0x20 path.

    Derived from the supplied vendor CH341DLL.DLL's CH341SetOutput routine.
    The 0xA1 0x6A format and bit-4 mask are visible in that routine's assembly.
    """
    if value != RELEASE:
        raise ValueError("only the released target is supported")
    return bytes((0xA1, 0x6A, 0x03, (value >> 8) & 0xEF, 0xFF,
                  value & 0xFF, 0, 0, 0, 0, 0))


def load_libusb():
    path = ctypes.util.find_library("usb-1.0")
    if not path:
        candidates = [os.environ.get("LIBUSB_LIBRARY_PATH", ""),
                      "/opt/homebrew/opt/libusb/lib/libusb-1.0.dylib",
                      "/usr/local/opt/libusb/lib/libusb-1.0.dylib"]
        path = next((candidate for candidate in candidates
                     if candidate and Path(candidate).is_file()), None)
    if not path:
        raise OSError("libusb 1.0 is unavailable")
    usb = ctypes.CDLL(path)
    pointer = ctypes.c_void_p
    usb.libusb_init.argtypes = [ctypes.POINTER(pointer)]
    usb.libusb_init.restype = ctypes.c_int
    usb.libusb_exit.argtypes = [pointer]
    usb.libusb_open_device_with_vid_pid.argtypes = [pointer, ctypes.c_uint16,
                                                     ctypes.c_uint16]
    usb.libusb_open_device_with_vid_pid.restype = pointer
    usb.libusb_close.argtypes = [pointer]
    usb.libusb_claim_interface.argtypes = [pointer, ctypes.c_int]
    usb.libusb_claim_interface.restype = ctypes.c_int
    usb.libusb_release_interface.argtypes = [pointer, ctypes.c_int]
    usb.libusb_release_interface.restype = ctypes.c_int
    usb.libusb_bulk_transfer.argtypes = [pointer, ctypes.c_ubyte,
                                         ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int,
                                         ctypes.POINTER(ctypes.c_int), ctypes.c_uint]
    usb.libusb_bulk_transfer.restype = ctypes.c_int
    return usb


class LibusbPort:
    """Synchronous libusb transport; only endpoint 0x02 OUT / 0x82 IN."""

    def __init__(self, usb=None):
        self.usb = usb or load_libusb()
        self.context = ctypes.c_void_p()
        self.handle = None
        self.claimed = False

    def open(self):
        rc = self.usb.libusb_init(ctypes.byref(self.context))
        if rc:
            raise OSError(f"libusb init failed: {rc}")
        try:
            self.handle = self.usb.libusb_open_device_with_vid_pid(
                self.context, VID, PID)
            if not self.handle:
                raise OSError("CH341A USB device 1a86:5512 was not found")
            rc = self.usb.libusb_claim_interface(self.handle, 0)
            if rc:
                raise OSError(f"could not claim CH341 interface: {rc}")
            self.claimed = True
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.handle:
            if self.claimed:
                self.usb.libusb_release_interface(self.handle, 0)
                self.claimed = False
            self.usb.libusb_close(self.handle)
            self.handle = None
        if self.context.value:
            self.usb.libusb_exit(self.context)
            self.context = ctypes.c_void_p()

    def _transfer(self, endpoint: int, payload: bytes | None, length: int) -> bytes:
        if not self.claimed:
            raise OSError("CH341 interface is not open")
        buffer = (ctypes.c_ubyte * length)()
        if payload is not None:
            buffer[:] = payload
        transferred = ctypes.c_int()
        rc = self.usb.libusb_bulk_transfer(
            self.handle, endpoint, buffer, length, ctypes.byref(transferred), 1000)
        if rc or transferred.value != length:
            raise OSError(f"CH341 endpoint 0x{endpoint:02x}: {rc}, "
                          f"{transferred.value}/{length} bytes")
        return bytes(buffer)

    def write(self, payload: bytes) -> None:
        if not payload:
            raise ValueError("empty CH341 output packet")
        self._transfer(OUT_ENDPOINT, payload, len(payload))

    def read(self, length: int) -> bytes:
        if length != 1:
            raise ValueError("expected a single I2C reply byte")
        return self._transfer(IN_ENDPOINT, None, length)


def usb_lock():
    """Return the non-blocking capture lock context manager."""
    import fcntl
    from contextlib import contextmanager

    @contextmanager
    def locked():
        USB_LOCK.parent.mkdir(parents=True, exist_ok=True)
        with USB_LOCK.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield lock
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    return locked()
