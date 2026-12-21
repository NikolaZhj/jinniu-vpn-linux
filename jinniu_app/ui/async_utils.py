"""Tiny helper to run blocking controller calls on daemon threads and deliver results on the GUI thread."""

from __future__ import annotations

import threading
from typing import Any, Callable

from PyQt6.QtCore import QObject, pyqtSignal

_LIVE: set["_Emitter"] = set()


class _Emitter(QObject):
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(object)
    progress = pyqtSignal(str)


def run_async(
    owner: Any,
    fn: Callable,
    on_success: Callable[[Any], None] | None = None,
    on_error: Callable[[BaseException], None] | None = None,
    on_progress: Callable[[str], None] | None = None,
    with_progress: bool = False,
) -> _Emitter:
    """Run *fn* in a background daemon thread; callbacks fire on the Qt main thread.

    If *with_progress* is True, *fn* receives a progress callback as its only
    argument.
    """
    em = _Emitter()
    _LIVE.add(em)

    def _finish() -> None:
        _LIVE.discard(em)

    def _on_ok(result: Any) -> None:
        try:
            if on_success is not None:
                on_success(result)
        except RuntimeError:
            pass
        finally:
            _finish()

    def _on_err(exc: BaseException) -> None:
        try:
            if on_error is not None:
                on_error(exc)
        except RuntimeError:
            pass
        finally:
            _finish()

    em.succeeded.connect(_on_ok)
    em.failed.connect(_on_err)
    if on_progress is not None:
        em.progress.connect(on_progress)

    def _target() -> None:
        try:
            result = fn(em.progress.emit) if with_progress else fn()
        except BaseException as exc:  # noqa: BLE001 - forwarded to the UI
            em.failed.emit(exc)
        else:
            em.succeeded.emit(result)

    threading.Thread(target=_target, name="jinniu-worker", daemon=True).start()
    return em


__all__ = ["run_async"]