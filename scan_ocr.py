"""Optional native OCR for textless PDF pages. Text remains explicitly attributed to OCR."""
import json
import os
import platform
import shutil
import subprocess
import tempfile
from functools import cache
from threading import BoundedSemaphore
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_OCR_SLOT = BoundedSemaphore(1)


@cache
def module_cache():
    return tempfile.TemporaryDirectory(prefix='proofmargin-swift-modules-')


def macos_ocr(raw, pages):
    if not pages or os.getenv('PROOFMARGIN_OCR') != 'macos':
        return []
    swift = shutil.which('swift')
    if platform.system() != 'Darwin' or not swift:
        raise ValueError('The optional macOS OCR mode needs macOS and the Swift command-line tools.')
    if not _OCR_SLOT.acquire(blocking=False):
        raise ValueError('OCR is already running for another paper. Try again shortly.')
    try:
        with tempfile.TemporaryDirectory(prefix='proofmargin-ocr-') as folder:
            work = Path(folder)
            pdf = work / 'scan.pdf'
            pdf.write_bytes(raw)
            result = subprocess.run(
                [swift, '-module-cache-path', module_cache().name,
                 str(ROOT / 'scripts' / 'macos_ocr.swift'), str(pdf), *map(str, pages[:20])],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=95, check=True,
                cwd=work,
            )
            return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise ValueError('macOS OCR could not complete. Check the Swift tools or try a text-layer PDF.') from None
    finally:
        _OCR_SLOT.release()
