"""Windows built-in OCR (Windows.Media.Ocr) bridge via PowerShell.

Used as fallback for scanned PDF uploads whose pages contain embedded raster images.
No third-party OCR binary is required on Windows 10/11; if the OCR engine or script
cannot run, callers receive {ok: False} with an actionable error message.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS1 = os.path.join(ROOT, "ocr_helper.ps1")


def ocr_available():
    return sys.platform.startswith("win") and os.path.exists(PS1)


def ocr_image(image_path, lang="zh-Hans-CN", timeout=90):
    """Run Windows OCR on an image file. Returns dict:
    {ok, lines: [{text, words:[{text,x,y,w,h}]}], width, height, lang, error}
    """
    if not ocr_available():
        return {"ok": False, "error": "Windows OCR helper is not available on this platform.", "lines": []}
    if lang not in ("zh-Hans-CN", "en-US"):
        lang = "zh-Hans-CN"
    exe = "powershell.exe" if sys.platform.startswith("win") else "powershell"
    cmd = [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", PS1,
           "-ImagePath", os.path.abspath(image_path), "-Lang", lang]
    try:
        creationflags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=creationflags)
    except Exception as e:
        return {"ok": False, "error": f"OCR process failed: {e}", "lines": []}
    raw = proc.stdout.decode("utf-8", errors="replace").strip()
    if not raw:
        err = proc.stderr.decode("utf-8", errors="replace").strip()[:300]
        return {"ok": False, "error": f"OCR returned no output. {err}", "lines": []}
    # tolerate stray output before the JSON line: take the last line that starts with '{'
    line = None
    for ln in reversed(raw.splitlines()):
        s = ln.strip()
        if s.startswith("{") and s.endswith("}"):
            line = s
            break
    if line is None:
        return {"ok": False, "error": "OCR output parse error", "raw": raw[:300], "lines": []}
    try:
        data = json.loads(line)
    except Exception as e:
        return {"ok": False, "error": f"OCR JSON decode error: {e}", "raw": raw[:300], "lines": []}
    data.setdefault("lines", [])
    return data
