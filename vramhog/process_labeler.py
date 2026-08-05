"""Turn a PID into a friendly label.

Most GPU consumers here are generic `python.exe`, so the raw name doesn't tell
ComfyUI from AnimateDiff. We inspect the command line (via psutil) and match a
small, extensible keyword map. Falls back to "<exe> (<pid>)".
"""

from __future__ import annotations

try:
    import psutil
    _HAVE_PSUTIL = True
except ImportError:  # pragma: no cover
    psutil = None
    _HAVE_PSUTIL = False

# Order matters: first match wins. Match against name + full command line, lower-cased.
KEYWORD_MAP: list[tuple[str, str]] = [
    ("comfyui", "ComfyUI"),
    ("animatediff", "AnimateDiff"),
    ("ollama", "Ollama"),
    ("stable-diffusion-webui", "A1111 WebUI"),
    ("automatic1111", "A1111 WebUI"),
    ("forge", "SD Forge"),
    ("kohya", "Kohya"),
    ("text-generation-webui", "Text-Gen WebUI"),
    ("invokeai", "InvokeAI"),
    ("whisper", "Whisper"),
    ("xformers", "PyTorch job"),
    ("davinci", "DaVinci Resolve"),
    ("resolve", "DaVinci Resolve"),
    ("blender", "Blender"),
    ("obs64", "OBS"),
    ("ffmpeg", "FFmpeg"),
    ("dwm.exe", "Desktop (DWM)"),
    ("chrome", "Chrome"),
    ("msedge", "Edge"),
    ("firefox", "Firefox"),
]


def match_label(name: str, cmdline: str) -> str | None:
    """Pure keyword matcher. Returns a friendly label or None."""
    hay = f"{name} {cmdline}".lower()
    for kw, label in KEYWORD_MAP:
        if kw in hay:
            return label
    return None


class ProcessLabeler:
    """Caches PID -> label so we don't re-query psutil every tick."""

    def __init__(self) -> None:
        self._cache: dict[int, str] = {}

    def label(self, pid: int) -> str:
        if pid in self._cache:
            return self._cache[pid]
        result = self._resolve(pid)
        self._cache[pid] = result
        return result

    def _resolve(self, pid: int) -> str:
        if not _HAVE_PSUTIL:
            return f"PID {pid}"
        try:
            proc = psutil.Process(pid)
            name = proc.name()
            try:
                cmdline = " ".join(proc.cmdline())
            except (psutil.AccessDenied, Exception):
                cmdline = ""
            friendly = match_label(name, cmdline)
            if friendly:
                return friendly
            return f"{name} ({pid})"
        except Exception:
            return f"PID {pid}"

    def forget_dead(self, live_pids: set[int]) -> None:
        """Drop cache entries for PIDs no longer present (called occasionally)."""
        for pid in list(self._cache):
            if pid not in live_pids:
                del self._cache[pid]
