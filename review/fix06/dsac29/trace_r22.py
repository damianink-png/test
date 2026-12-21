"""Crash-resistant DS Compare diagnostic journal.

Writes BEFORE/AFTER markers directly to the OS. Stage changes and errors
always force a disk sync. DSCOMPARE_TRACE_BREP=1 also syncs every pair.
Diagnostics never decide a geometry match.
"""
from __future__ import annotations
from contextlib import contextmanager
from functools import cache
import atexit
from datetime import datetime,timezone
from pathlib import Path
import faulthandler,json,os,sys,time,threading,tempfile

_path=None
_enabled=False
_pair_enabled=False
_sync_every_pair=False
_next_pair_sync=0.
_lock=threading.RLock()
_start=time.perf_counter()
_brep_count=0
_fault_log=None
_last_stage=None
_last_event=None
_heartbeat_started=False

@cache
def _windows_memory_api():
    """Bind the Windows 7+ kernel entry points once, without an extra DLL."""
    import ctypes
    from ctypes import wintypes

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ('cb', wintypes.DWORD),
            ('PageFaultCount', wintypes.DWORD),
            ('PeakWorkingSetSize', ctypes.c_size_t),
            ('WorkingSetSize', ctypes.c_size_t),
            ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
            ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
            ('PagefileUsage', ctypes.c_size_t),
            ('PeakPagefileUsage', ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    read = kernel.K32GetProcessMemoryInfo
    read.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD]
    read.restype = wintypes.BOOL
    handle = kernel.GetCurrentProcess()

    def sample():
        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if read(handle, ctypes.byref(counters), counters.cb):
            return (round(counters.WorkingSetSize / 1048576, 2),
                    round(counters.PeakWorkingSetSize / 1048576, 2))
        return None, None

    return sample


def memory_mib():
    """Current/peak resident memory. Sampling must never stop CAD analysis."""
    if sys.platform == 'win32':
        try:
            sample = _windows_memory_api()
            return sample()
        except (AttributeError, OSError, TypeError, ValueError):
            return None, None

    values = {}
    try:
        with open('/proc/self/status', encoding='utf-8') as stream:
            for line in stream:
                if not line.startswith(('VmRSS:', 'VmHWM:')):
                    continue
                key, _, raw = line.partition(':')
                fields = raw.split(maxsplit=1)
                if fields:
                    try:
                        values[key] = round(int(fields[0]) / 1024, 2)
                    except (ValueError, OverflowError):
                        continue
                if len(values) == 2:
                    break
    except (OSError, UnicodeError):
        pass
    return values.get('VmRSS'), values.get('VmHWM')


@atexit.register
def _close_fault_log():
    global _fault_log
    with _lock:
        if _fault_log is None:
            return
        # Both hooks keep the descriptor until retargeted or cancelled.
        faulthandler.cancel_dump_traceback_later()
        faulthandler.disable()
        _fault_log.close()
        _fault_log = None


def setup(output):
    """Open a separate faulthandler file; never rely on Python try/except for native crashes."""
    global _path,_enabled,_pair_enabled,_fault_log,_start,_brep_count,_heartbeat_started
    global _sync_every_pair,_next_pair_sync
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    _path=output/'_ETAPY_DIAGNOSTYKA.jsonl'
    _start=time.perf_counter();_brep_count=0
    _enabled=True
    pair_mode=os.getenv('DSCOMPARE_TRACE_BREP')
    _pair_enabled=pair_mode in (None,'1')
    _sync_every_pair=pair_mode=='1'
    _next_pair_sync=0.
    try:
        # Keep the live Windows handle outside disposable output/test folders.
        # A running worker may outlive the session and lock TemporaryDirectory.
        if os.name == 'nt':
            diagnostic_dir = Path(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir()) / 'DSCompare' / 'logs'
            diagnostic_dir.mkdir(parents=True, exist_ok=True)
            fault_path = diagnostic_dir / ('AWARIA_PYTHON_FAULTHANDLER_%s_%s.txt' %
                                           (os.getpid(), datetime.now().strftime('%Y%m%d_%H%M%S_%f')))
        else:
            fault_path = output / 'AWARIA_PYTHON_FAULTHANDLER.txt'
        with _lock:
            _close_fault_log()
            _fault_log=open(fault_path,'a',encoding='utf-8',buffering=1)
            faulthandler.enable(file=_fault_log,all_threads=True)
            # A native hang may never raise Python exception; dump current stacks every 180s.
            faulthandler.dump_traceback_later(180,repeat=True,file=_fault_log)
    except (OSError,RuntimeError,ValueError):
        _close_fault_log()
    mark('worker','BEGIN',trace_brep=_pair_enabled)
    if not _heartbeat_started:
        _heartbeat_started=True
        def heartbeat():
            while True:
                time.sleep(15)
                try:mark('heartbeat','ALIVE',active_stage=_last_stage,last_event=_last_event)
                except Exception:pass
        threading.Thread(target=heartbeat,name='DSCompare-Diagnostics-Heartbeat',daemon=True).start()

def mark(stage,event,**metadata):
    if not _enabled or _path is None:return
    global _last_stage,_last_event,_next_pair_sync
    with _lock:
        now=time.perf_counter()
        sync=(_sync_every_pair or event not in ('PAIR_BEGIN','PAIR_END')
              or stage!=_last_stage or now>=_next_pair_sync)
        if stage!='heartbeat':
            _last_stage=str(stage);_last_event=str(event)
        rss,peak=memory_mib()
        record={'utc':datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
                'elapsed_s':round(now-_start,3),'pid':os.getpid(),
                'stage':str(stage),'event':str(event),
                'rss_mib':rss,'peak_rss_mib':peak,'brep_calls':_brep_count}
        record.update(metadata)
        data=(json.dumps(record,ensure_ascii=False,default=str)+'\n').encode('utf-8')
        try:
            fd=os.open(str(_path),os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o644)
            try:
                # No Python buffer can hide the active pair after an OCCT
                # crash. Coalesce only disk barriers in bursts of fast calls.
                os.write(fd,data)
                if sync:
                    os.fsync(fd)
                    _next_pair_sync=now+.25
            finally:os.close(fd)
        except OSError:
            # A logging failure must never change matching semantics.
            pass

@contextmanager
def phase(stage,**metadata):
    mark(stage,'BEGIN',**metadata)
    t=time.perf_counter()
    try:
        yield
    except BaseException as exc:
        mark(stage,'ERROR',elapsed_stage_s=round(time.perf_counter()-t,3),error=repr(exc))
        raise
    else:
        mark(stage,'END',elapsed_stage_s=round(time.perf_counter()-t,3))

def brep_call(stage,i,j,func,*args,**kwargs):
    """Trace a potentially unsafe native call without changing its outcome."""
    global _brep_count
    if not _enabled:return func(*args,**kwargs)
    with _lock:_brep_count+=1;number=_brep_count
    start=time.perf_counter()
    if _pair_enabled:mark(stage,'PAIR_BEGIN',a_id=i,b_id=j,call=number)
    try:answer=func(*args,**kwargs)
    except BaseException as exc:
        mark(stage,'PAIR_ERROR',a_id=i,b_id=j,call=number,
             duration_s=round(time.perf_counter()-start,3),error=repr(exc))
        raise
    if _pair_enabled:mark(stage,'PAIR_END',a_id=i,b_id=j,call=number,
                           duration_s=round(time.perf_counter()-start,3),result=(bool(answer[0]) if isinstance(answer,tuple) and isinstance(answer[0],(bool,int,float)) else (answer if isinstance(answer,(bool,int,float)) else None)))
    return answer
