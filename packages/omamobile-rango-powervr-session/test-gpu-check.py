#!/usr/bin/env python3
"""Check payload/gpu-check against a fake powervr driver.

The fake answers DRM_IOCTL_VERSION and DRM_IOCTL_PVR_DEV_QUERY the way
drivers/gpu/drm/imagination/pvr_drv.c does (the quirk query in two calls,
must-have quirks first), so query() and verdict() run as on the device.
"""
from importlib.machinery import SourceFileLoader
from pathlib import Path
import ctypes

check = SourceFileLoader("gpu_check", str(Path(__file__).resolve().parent / "payload/gpu-check")).load_module()
LGA1, LGA2 = check.LGA1, check.LGA2
RANGO = (71 << 48) | (2 << 32) | (2448 << 16) | 1212


class FakeDriver:
    def __init__(self, name="powervr", version=(1, 1, 0), gpu_id=RANGO,
                 musthave=(LGA1,), optional=(LGA2, 65104, 69700, 74812, 77899)):
        self.name, self.version, self.gpu_id = name.encode(), version, gpu_id
        self.musthave, self.optional = list(musthave), list(optional)

    def ioctl(self, fd, request, arg):
        if request == check.DRM_IOCTL_VERSION:
            arg.major, arg.minor, arg.patchlevel = self.version
            ctypes.memmove(arg.name, self.name, min(len(self.name), arg.name_len))
            arg.name_len = len(self.name)
        elif request == check.DRM_IOCTL_PVR_DEV_QUERY:
            if arg.type == check.GPU_INFO_GET:
                check.GpuInfo.from_address(arg.pointer).gpu_id = self.gpu_id
            elif arg.type == check.QUIRKS_GET:
                query = check.Quirks.from_address(arg.pointer)
                out = self.musthave + self.optional
                if query.quirks:
                    if query.count < len(out):
                        raise OSError(7, "Argument list too long")
                    ctypes.memmove(query.quirks, (ctypes.c_uint32 * len(out))(*out), 4 * len(out))
                query.count, query.musthave_count = len(out), len(self.musthave)
            else:
                raise OSError(22, "Invalid argument")
        else:
            raise OSError(25, "Inappropriate ioctl for device")
        return 0


def run(driver):
    check.fcntl.ioctl = driver.ioctl
    return check.verdict(check.query(-1))


# The release module and a test module (gpu-prep 0.1.0-3.3): both report the
# Laguna quirks with the Laguna parameters set; which build it is does not matter.
assert run(FakeDriver()) is None
assert run(FakeDriver(version=(1, 2, 0), musthave=(LGA1, 49927, 62269),
                      optional=(LGA2, 48545, 51764, 65104, 69700, 74812, 77899))) is None
assert ctypes.sizeof(check.DrmVersion) == 64 and ctypes.sizeof(check.DevQueryArgs) == 16
assert check.DRM_IOCTL_VERSION == 0xC0406400 and check.DRM_IOCTL_PVR_DEV_QUERY == 0xC0106440

refusals = {
    "not powervr": (FakeDriver(name="msm"), "driver is 'msm'"),
    "UAPI 1.0": (FakeDriver(version=(1, 0, 0)), "UAPI is 1.0"),
    "UAPI 2.x": (FakeDriver(version=(2, 0, 0)), "UAPI is 2.0"),
    "another GPU": (FakeDriver(gpu_id=(36 << 48) | (53 << 32) | (104 << 16) | 796), "GPU is 36.53.104.796"),
    "no LGA1": (FakeDriver(musthave=(), optional=(LGA2, 65104)), "Laguna quirk LGA1"),
    "no LGA2": (FakeDriver(optional=(65104, 69700)), "Laguna quirk LGA2"),
    "unknown must-have": (FakeDriver(musthave=(LGA1, 47217)), "does not support: 0xb871"),
    "no quirks": (FakeDriver(musthave=(), optional=()), "Laguna quirk LGA1"),
}
for case, (driver, reason) in refusals.items():
    got = run(driver)
    assert got and reason in got, (case, got)


class Broken(FakeDriver):
    def ioctl(self, fd, request, arg):
        if request == check.DRM_IOCTL_PVR_DEV_QUERY:
            raise OSError(25, "Inappropriate ioctl for device")
        return super().ioctl(fd, request, arg)


check.fcntl.ioctl = Broken().ioctl
check.os.open = lambda *a: -1
check.os.close = lambda fd: None
assert check.main(["gpu-check", "/dev/dri/renderD128"]) == 1
check.fcntl.ioctl = FakeDriver().ioctl
assert check.main(["gpu-check", "/dev/dri/renderD128"]) == 0
print("PASS gpu-check: release and test module accepted; other driver, UAPI, GPU, missing Laguna quirk, "
      "unsupported must-have quirk and a node without the powervr queries refused")
