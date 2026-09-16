"""
process_loopback.py — Capture what meeting apps render, not a headphone mix.

WH-1000XM4 calls use Bluetooth Hands-Free. WASAPI loopback of stereo
Headphones is then all zeros, and a blocking PyAudio read waits forever.
Windows process loopback (VAD\\Process_Loopback) taps Brave/Zoom/Teams
before the Bluetooth profile. Overlay PID is excluded so cloned speech
is not transcribed.
"""

import ctypes
import os
import queue
import threading
import time
from ctypes import HRESULT, POINTER, byref, c_uint64, c_ulong, c_ushort, c_void_p
from ctypes.wintypes import DWORD, HANDLE, WORD

from comtypes import COMMETHOD, COMObject, GUID, IUnknown

from pcm_queue import QueuedMonoReader

VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK = "VAD\\Process_Loopback"
AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK = 1
PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE = 0
PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE = 1
VT_BLOB = 0x41
AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_STREAMFLAGS_EVENTCALLBACK = 0x00040000
AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM = 0x80000000
AUDCLNT_BUFFERFLAGS_SILENT = 0x1
WAVE_FORMAT_PCM = 1
COINIT_MULTITHREADED = 0
WAIT_OBJECT_0 = 0
IID_IAudioClient = GUID("{1CB9AD4C-DBFA-4C32-B178-C2F568A703B2}")
IID_IAgileObject = GUID("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", WORD),
        ("nChannels", WORD),
        ("nSamplesPerSec", DWORD),
        ("nAvgBytesPerSec", DWORD),
        ("nBlockAlign", WORD),
        ("wBitsPerSample", WORD),
        ("cbSize", WORD),
    ]


class AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS(ctypes.Structure):
    _fields_ = [
        ("TargetProcessId", DWORD),
        ("ProcessLoopbackMode", DWORD),
    ]


class AUDIOCLIENT_ACTIVATION_PARAMS(ctypes.Structure):
    _fields_ = [
        ("ActivationType", DWORD),
        ("ProcessLoopbackParams", AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS),
    ]


class _BLOB(ctypes.Structure):
    _fields_ = [("cbSize", c_ulong), ("pBlobData", c_void_p)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", c_ushort),
        ("wReserved1", c_ushort),
        ("wReserved2", c_ushort),
        ("wReserved3", c_ushort),
        ("blob", _BLOB),
    ]


class IAgileObject(IUnknown):
    _iid_ = IID_IAgileObject
    _methods_ = []


class IActivateAudioInterfaceAsyncOperation(IUnknown):
    _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
    _methods_ = (
        COMMETHOD(
            [],
            HRESULT,
            "GetActivateResult",
            (["out"], POINTER(HRESULT), "activateResult"),
            (["out"], POINTER(POINTER(IUnknown)), "activatedInterface"),
        ),
    )


class IActivateAudioInterfaceCompletionHandler(IUnknown):
    _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
    _methods_ = (
        COMMETHOD(
            [],
            HRESULT,
            "ActivateCompleted",
            (["in"], POINTER(IActivateAudioInterfaceAsyncOperation), "activateOperation"),
        ),
    )


class IAudioClient(IUnknown):
    _iid_ = IID_IAudioClient
    _methods_ = (
        COMMETHOD(
            [],
            HRESULT,
            "Initialize",
            (["in"], DWORD, "ShareMode"),
            (["in"], DWORD, "StreamFlags"),
            (["in"], ctypes.c_longlong, "hnsBufferDuration"),
            (["in"], ctypes.c_longlong, "hnsPeriodicity"),
            (["in"], POINTER(WAVEFORMATEX), "pFormat"),
            (["in"], POINTER(GUID), "AudioSessionGuid"),
        ),
        COMMETHOD([], HRESULT, "GetBufferSize", (["out"], POINTER(c_ulong), "pNumBufferFrames")),
        COMMETHOD([], HRESULT, "GetStreamLatency", (["out"], POINTER(ctypes.c_longlong), "phnsLatency")),
        COMMETHOD([], HRESULT, "GetCurrentPadding", (["out"], POINTER(c_ulong), "pNumPaddingFrames")),
        COMMETHOD(
            [],
            HRESULT,
            "IsFormatSupported",
            (["in"], DWORD, "ShareMode"),
            (["in"], POINTER(WAVEFORMATEX), "pFormat"),
            (["out"], POINTER(POINTER(WAVEFORMATEX)), "ppClosestMatch"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetMixFormat",
            (["out"], POINTER(POINTER(WAVEFORMATEX)), "ppDeviceFormat"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetDevicePeriod",
            (["out"], POINTER(ctypes.c_longlong), "phnsDefaultDevicePeriod"),
            (["out"], POINTER(ctypes.c_longlong), "phnsMinimumDevicePeriod"),
        ),
        COMMETHOD([], HRESULT, "Start"),
        COMMETHOD([], HRESULT, "Stop"),
        COMMETHOD([], HRESULT, "Reset"),
        COMMETHOD([], HRESULT, "SetEventHandle", (["in"], HANDLE, "eventHandle")),
        COMMETHOD(
            [],
            HRESULT,
            "GetService",
            (["in"], POINTER(GUID), "iid"),
            (["out"], POINTER(POINTER(IUnknown)), "ppv"),
        ),
    )


class IAudioCaptureClient(IUnknown):
    _iid_ = GUID("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
    _methods_ = (
        COMMETHOD(
            [],
            HRESULT,
            "GetBuffer",
            (["out"], POINTER(c_void_p), "ppData"),
            (["out"], POINTER(c_ulong), "pNumFramesToRead"),
            (["out"], POINTER(DWORD), "pdwFlags"),
            (["out"], POINTER(c_uint64), "pu64DevicePosition"),
            (["out"], POINTER(c_uint64), "pu64QPCPosition"),
        ),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_ulong, "NumFramesRead")),
        COMMETHOD(
            [],
            HRESULT,
            "GetNextPacketSize",
            (["out"], POINTER(c_ulong), "pNumFramesInNextPacket"),
        ),
    )


def bind_activate(mmdevapi):
    """ctypes bindings for ActivateAudioInterfaceAsync. Keep c_wchar_p qualified."""
    activate = mmdevapi.ActivateAudioInterfaceAsync
    activate.argtypes = [
        ctypes.c_wchar_p,
        POINTER(GUID),
        POINTER(PROPVARIANT),
        c_void_p,
        POINTER(c_void_p),
    ]
    activate.restype = HRESULT
    return activate


def _pcm_format():
    fmt = WAVEFORMATEX()
    fmt.wFormatTag = WAVE_FORMAT_PCM
    fmt.nChannels = 2
    fmt.nSamplesPerSec = 44100
    fmt.wBitsPerSample = 16
    fmt.nBlockAlign = 4
    fmt.nAvgBytesPerSec = 44100 * 4
    fmt.cbSize = 0
    return fmt


def _fail(hr, what):
    return RuntimeError("{} failed hr=0x{:08X}".format(what, hr & 0xFFFFFFFF))


class _ActivationHandler(COMObject):
    _com_interfaces_ = [IActivateAudioInterfaceCompletionHandler, IAgileObject]

    def __init__(self, done_event, bucket):
        super().__init__()
        self._done_event = done_event
        self._bucket = bucket

    def ActivateCompleted(self, operation):
        try:
            activate_hr, punk = operation.GetActivateResult()
            if activate_hr < 0 or punk is None:
                self._bucket["error"] = _fail(activate_hr, "GetActivateResult")
            else:
                self._bucket["client"] = punk.QueryInterface(IAudioClient)
        except Exception as exc:
            self._bucket["error"] = exc
        self._done_event.set()
        return 0


class ProcessLoopbackSource:
    """SpeechRecognition-compatible capture of other apps' render streams."""

    def __init__(self, chunk_size=2048):
        self.CHUNK = chunk_size
        self.SAMPLE_WIDTH = 2
        self.SAMPLE_RATE = 44100
        self.stream = None
        self.device_name = "meeting apps [process loopback]"
        self.kind = "PROCESS"
        self._stop = threading.Event()
        self._thread = None
        self._queue = queue.Queue(maxsize=48)
        self._event = None
        self._client = None
        self._capture = None
        self._handler = None
        self._ready = threading.Event()
        self._error = None

    def __enter__(self):
        self._thread = threading.Thread(target=self._run, name="process-loopback", daemon=True)
        self._thread.start()
        if not self._ready.wait(8.0):
            self.__exit__(None, None, None)
            raise RuntimeError("Process loopback activation timed out")
        if self._error is not None:
            self.__exit__(None, None, None)
            raise self._error
        self.stream = QueuedMonoReader(self._queue, 2, self.CHUNK)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self._stop.set()
        if self._event:
            ctypes.windll.kernel32.SetEvent(self._event)
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=2.0)
        self.stream = None

    def _run(self):
        ole32 = ctypes.windll.ole32
        hr = ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        if hr not in (0, 1):
            self._error = _fail(hr, "CoInitializeEx")
            self._ready.set()
            return
        try:
            self._capture_loop()
        except Exception as exc:
            self._error = exc
            self._ready.set()
        finally:
            self._teardown_audio()
            ole32.CoUninitialize()

    def _capture_loop(self):
        kernel32 = ctypes.windll.kernel32
        bucket = {}
        done = threading.Event()
        params = AUDIOCLIENT_ACTIVATION_PARAMS()
        params.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK
        params.ProcessLoopbackParams.TargetProcessId = os.getpid()
        params.ProcessLoopbackParams.ProcessLoopbackMode = (
            PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE
        )
        propvar = PROPVARIANT()
        propvar.vt = VT_BLOB
        propvar.blob.cbSize = ctypes.sizeof(params)
        propvar.blob.pBlobData = ctypes.cast(byref(params), c_void_p)
        self._handler = _ActivationHandler(done, bucket)
        handler_iface = self._handler.QueryInterface(IActivateAudioInterfaceCompletionHandler)
        self._handler_iface = handler_iface
        mmdevapi = ctypes.WinDLL("Mmdevapi")
        activate = bind_activate(mmdevapi)
        op = c_void_p()
        hr = activate(
            VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK,
            byref(IID_IAudioClient),
            byref(propvar),
            ctypes.cast(handler_iface, c_void_p),
            byref(op),
        )
        if hr < 0:
            raise _fail(hr, "ActivateAudioInterfaceAsync")
        if not done.wait(6.0):
            raise RuntimeError("Process loopback ActivateCompleted timed out")
        if "error" in bucket:
            raise bucket["error"]
        client = bucket["client"]
        fmt = _pcm_format()
        flags = (
            AUDCLNT_STREAMFLAGS_LOOPBACK
            | AUDCLNT_STREAMFLAGS_EVENTCALLBACK
            | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM
        )
        hr = client.Initialize(AUDCLNT_SHAREMODE_SHARED, flags, 0, 0, byref(fmt), None)
        if hr < 0:
            raise _fail(hr, "IAudioClient.Initialize")
        event = kernel32.CreateEventW(None, False, False, None)
        if not event:
            raise RuntimeError("CreateEventW failed")
        self._event = event
        hr = client.SetEventHandle(event)
        if hr < 0:
            raise _fail(hr, "SetEventHandle")
        svc = client.GetService(byref(IAudioCaptureClient._iid_))
        capture = svc.QueryInterface(IAudioCaptureClient)
        hr = client.Start()
        if hr < 0:
            raise _fail(hr, "IAudioClient.Start")
        self._client = client
        self._capture = capture
        self._ready.set()
        while not self._stop.is_set():
            kernel32.WaitForSingleObject(event, 50)
            self._pump(capture)

    def _pump(self, capture):
        while True:
            remaining = capture.GetNextPacketSize()
            if not remaining:
                return
            data_ptr, frames, flags, _pos, _qpc = capture.GetBuffer()
            nbytes = int(frames) * 4
            if flags & AUDCLNT_BUFFERFLAGS_SILENT or not data_ptr:
                payload = b"\x00" * nbytes
            else:
                payload = ctypes.string_at(data_ptr, nbytes)
            capture.ReleaseBuffer(frames)
            if not payload:
                continue
            try:
                self._queue.put_nowait(payload)
            except queue.Full:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    pass
                try:
                    self._queue.put_nowait(payload)
                except queue.Full:
                    pass

    def _teardown_audio(self):
        client = self._client
        self._client = None
        self._capture = None
        if client is not None:
            try:
                client.Stop()
            except Exception:
                pass
        event = self._event
        self._event = None
        if event:
            ctypes.windll.kernel32.CloseHandle(event)
        time.sleep(0.02)
