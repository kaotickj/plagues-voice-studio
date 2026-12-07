"""Isolated Python3.13 bootstrap; imports only explicitly shipped app sources."""
import json
import faulthandler
import os
from pathlib import Path
import signal
import sys


def arm_parent_death(expected_parent, *, may_pause=False):
    """Linux child-only lifecycle guard, armed before any model import."""
    import ctypes
    if sys.platform != 'linux' or os.getppid() != expected_parent:
        raise RuntimeError('The owning Voice Studio parent exited before ROCm bootstrap')
    libc = ctypes.CDLL(None, use_errno=True)
    # SIGTERM can stay pending indefinitely for a SIGSTOP-paused worker.
    exit_signal = signal.SIGKILL if may_pause else signal.SIGTERM
    if libc.prctl(1, exit_signal, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
        raise OSError(ctypes.get_errno(), 'Could not arm owned ROCm child parent-death signal')
    if os.getppid() != expected_parent:
        raise RuntimeError('The owning Voice Studio parent exited during ROCm bootstrap')
    return dict(signal=exit_signal.name, parent_pid=expected_parent, scope='owned Linux ROCm child only')


if __name__ == '__main__':
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    faulthandler.enable()
    sys.dont_write_bytecode = True
    request, response = map(Path, sys.argv[1:])
    data = json.loads(request.read_text(encoding='utf-8'))
    data['parent_death_guard'] = arm_parent_death(int(data['parent_pid']),
        may_pause=data.get('cooldown_guard_active') is True)
    sys.path[:0] = [data['overlay'], data['source_root']]
    from chatterbox_studio.rocm_child import run
    run(data, response)
