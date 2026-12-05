"""Per-life authoritative position watchdog for host-side bot navigation."""
from dataclasses import dataclass
import math


@dataclass
class NavigationRecovery:
    origin: tuple | None = None
    stalled: float = 0.
    remaining: float = 0.
    failed_goal: tuple | None = None
    blacklist: float = 0.

    def observe(self, here, dt, destination, *, holding=False):
        """Return True when a blocked route should be abandoned.

        Observe actual positions rather than proposed moves. A bounded time
        window tolerates turns, jumps and staggered planning delays.
        """
        dt = min(.10, max(0., dt))
        self.remaining = max(0., self.remaining-dt)
        self.blacklist = max(0., self.blacklist-dt)
        if self.blacklist == 0.:
            self.failed_goal = None
        if holding and not self.override(destination):
            self.origin, self.stalled = here, 0.
            return False
        if self.origin is None or math.dist(here, self.origin) >= .20:
            self.origin, self.stalled = here, 0.
            return False
        self.stalled += dt
        if self.stalled < 2.5:
            return False
        self.origin, self.stalled = here, 0.
        self.remaining = 3.
        if destination is not None:
            self.failed_goal, self.blacklist = tuple(destination), 6.
        return True

    def override(self, destination):
        return (self.remaining > 0. or
                (self.blacklist > 0. and destination is not None
                 and self.failed_goal is not None
                 and math.dist(destination, self.failed_goal) < .75))
