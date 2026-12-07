"""Voice Studio's opt-in cooldown for its isolated Linux Chatterbox worker."""

from contextlib import contextmanager
import os
from pathlib import Path
import signal
import stat

PAUSE_C = 98
RESUME_C = 85
MAX_PAUSE_SECONDS = 30
# Reported PCI identity of the verified Gigabyte Radeon RX 7600 XT.
_PROFILE = ("0x1002", "0x7480", "0x1458", "0x2418")
_PCI_FIELDS = ("vendor", "device", "subsystem_vendor", "subsystem_device")
_DEVICE_SELECTORS = ("HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES",
                     "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL")


class CooldownUnavailable(RuntimeError):
    pass


def junction_reader(drm=Path('/sys/class/drm')):
    """Require an unambiguous device, then select only the known Radeon profile."""
    if any(name in os.environ for name in _DEVICE_SELECTORS):
        raise CooldownUnavailable('a GPU selection override prevents verifying the active GPU')
    try:
        candidates = {card.resolve() for card in drm.glob('card[0-9]*')
                      if card.name[4:].isdigit()}
        if len(candidates) != 1:
            raise CooldownUnavailable('one identifiable DRM GPU is required')
        card, = candidates
        device = (card / 'device').resolve()
        if (device / 'driver').resolve().name != 'amdgpu':
            raise CooldownUnavailable('the DRM GPU is not using the AMDGPU driver')
        if tuple((device / name).read_text().strip().lower()
                 for name in _PCI_FIELDS) != _PROFILE:
            raise CooldownUnavailable('this Radeon does not have a validated cooldown profile')
        junction = []
        for hwmon in (device / 'hwmon').glob('hwmon*'):
            if (hwmon / 'name').read_text().strip() != 'amdgpu':
                continue
            for label in hwmon.glob('temp*_label'):
                if label.read_text().strip() == 'junction':
                    prefix = label.name.removesuffix('_label')
                    junction.append((hwmon / (prefix + '_input'), hwmon / (prefix + '_crit')))
        if len(junction) != 1 or junction[0][1].read_text().strip() != '110000':
            raise CooldownUnavailable('the expected junction sensor and critical reading were not found')
        sensor = junction[0][0]
    except (OSError, ValueError) as exc:
        raise CooldownUnavailable('Radeon junction telemetry could not be identified') from exc

    def read():
        try:
            value = int(sensor.read_text()) / 1000
        except (OSError, ValueError) as exc:
            raise CooldownUnavailable('Radeon junction telemetry could not be read') from exc
        if not 0 < value < 200:
            raise CooldownUnavailable('Radeon junction telemetry was invalid')
        return value

    read()
    return read


@contextmanager
def cooldown_lease(path):
    """Optional guarded path uses the existing coordination inode, not a setting shared by apps."""
    import fcntl

    fd = None
    try:
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            fd = os.open(path, flags)
        except FileNotFoundError:
            from .paths import user_data_dir
            directory = user_data_dir()
            dirfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                details = os.fstat(dirfd)
                if details.st_uid != os.getuid() or details.st_mode & 0o022:
                    raise OSError('Voice Studio storage is not private from other writers')
                fd = os.open('rocm-cooldown.lock', flags | os.O_CREAT | os.O_NONBLOCK, 0o600, dir_fd=dirfd)
                details = os.fstat(fd)
                if details.st_uid != os.getuid() or details.st_nlink != 1 or details.st_mode & 0o077:
                    raise OSError('Voice Studio cooldown lock is not private')
            finally:
                os.close(dirfd)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError('GPU lease is not a regular file')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        if fd is not None:
            os.close(fd)
        raise RuntimeError('GPU cooldown could not acquire the GPU lease. Is another job running?') from exc
    try:
        yield fd
    finally:
        os.close(fd)


class Cooldown:
    def __init__(self, read, report):
        self.read, self.report = read, report
        self.started = None
        self.total_paused = 0.0
        self.pause_count = 0

    @property
    def paused(self):
        return self.started is not None

    def elapsed_paused(self, now):
        return self.total_paused + (now - self.started if self.paused else 0)

    def step(self, now, send):
        junction = self.read()
        # Resume wins when sensor recovery and the timeout are observed together.
        if self.paused and junction <= RESUME_C:
            send(signal.SIGCONT)
            self.total_paused += now - self.started
            self.started = None
            self.report('GPU cooled. Narration resumed.')
        elif self.paused and now - self.started >= MAX_PAUSE_SECONDS:
            raise RuntimeError('GPU did not cool to 85°C within 30 seconds. The incomplete narration part was not accepted.')
        elif not self.paused and junction >= PAUSE_C:
            send(signal.SIGSTOP)
            self.started = now
            self.pause_count += 1
            self.report('Paused to cool the GPU. Narration will resume automatically.')
