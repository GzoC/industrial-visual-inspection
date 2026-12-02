"""Publicación de un directorio completo, sin reemplazar destinos."""

import ctypes
import os
import sys
from contextlib import contextmanager
from tempfile import TemporaryDirectory

from .data import output_path


@contextmanager
def publish(path, sources=(), input_dirs=()):
    target = output_path(path, sources, input_dirs)
    target.parent.mkdir(parents=True, exist_ok=True)
    if os.path.lexists(target):
        raise FileExistsError(f"El destino ya existe: {target}")
    with TemporaryDirectory(dir=target.parent, prefix=".ivi-") as temp:
        staging = type(target)(temp) / "batch"
        staging.mkdir()
        yield staging
        if sys.platform.startswith("linux"):
            # rename(2) puede sustituir directorios vacíos. RENAME_NOREPLACE también
            # protege un destino creado concurrentemente después de la comprobación.
            libc = ctypes.CDLL(None, use_errno=True)
            result = libc.renameat2(-100, os.fsencode(staging), -100, os.fsencode(target), 1)
            if result:
                errno = ctypes.get_errno()
                raise OSError(errno, os.strerror(errno), str(target))
        else:
            if os.path.lexists(target):
                raise FileExistsError(f"El destino ya existe: {target}")
            staging.rename(target)
