"""Amphi : notes de cours à partir d'un enregistrement et des supports."""


def _bibliotheques_cpp():
    """Charge les bibliothèques C++ de Microsoft installées avec Amphi (paquet msvc-runtime).

    onnxruntime, ctranslate2 et pymupdf ont besoin de msvcp140.dll, absente d'un Windows neuf.
    Chargée ici en premier, c'est elle que Windows leur donne ensuite.
    """
    import ctypes
    import sys
    from pathlib import Path
    for nom in ("msvcp140.dll", "msvcp140_1.dll", "vcomp140.dll"):
        dll = Path(sys.prefix) / "Scripts" / nom
        if dll.exists():
            try:
                ctypes.WinDLL(str(dll))
            except OSError:
                pass


_bibliotheques_cpp()
