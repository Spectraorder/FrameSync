"""A display mode, the same on every operating system."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Mode:
    width: int
    height: int
    bpp: int
    hz: int                    # as shown to the user: 59.94 Hz is called 59
    interlaced: bool
    effective_hz: float        # the real refresh rate
    variant: tuple = ()        # anything else that must stay the same when only the rate changes
    id: object = None          # how the operating system refers to this mode

    def __str__(self):
        return f"{self.width}x{self.height} @ {self.hz}Hz" + (" (i)" if self.interlaced else "")


def shown_hz(hz: float) -> int:
    """The usual name of a rate, as Windows does it: 59.94 -> 59 and 23.976 -> 23, but 59.997 -> 60."""
    n = round(hz)
    return n - 1 if (n % 24 == 0 or n % 30 == 0) and abs(hz - n / 1.001) < 0.01 else n
