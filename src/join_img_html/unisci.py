"""Unione orizzontale delle immagini di una figura (vista + scala colori)."""

from __future__ import annotations

import io
import re
import sys

from PIL import Image

__all__ = ["unisci", "apri_scala", "nome_file", "EMF_SUPPORTATO"]

# Pillow disegna WMF/EMF con le API di Windows: altrove le apre ma non le renderizza.
EMF_SUPPORTATO = sys.platform == "win32"


def unisci(immagini: list[Image.Image], sfondo: tuple[int, int, int] | None = None) -> Image.Image:
    """Affianca le immagini da sinistra a destra, allineate in alto.

    sfondo=None: tela RGBA trasparente, immagini incollate senza maschera (comportamento storico
    di join_img_html). sfondo=(r, g, b): tela RGB di quel colore, trasparenze composte sullo sfondo.
    """
    larghezza = sum(im.width for im in immagini)
    altezza = max(im.height for im in immagini)

    if sfondo is None:
        tela = Image.new("RGBA", (larghezza, altezza))
        x = 0
        for im in immagini:
            tela.paste(im, (x, 0))
            x += im.width
        return tela

    tela = Image.new("RGB", (larghezza, altezza), sfondo)
    x = 0
    for im in immagini:
        if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
            im = im.convert("RGBA")
            tela.paste(im, (x, 0), im)
        else:
            tela.paste(im.convert("RGB"), (x, 0))
        x += im.width
    return tela


def apri_scala(dati: bytes, altezza: int | None = None, dpi: float | None = None) -> Image.Image:
    """Renderizza una scala vettoriale (EMF/WMF).

    dpi: risoluzione esplicita; altrimenti, se è data l'altezza, i dpi sono scelti in modo che
    l'immagine sia alta `altezza` pixel; altrimenti si usano i dpi del file.
    """
    if not EMF_SUPPORTATO:
        raise RuntimeError("la resa di EMF/WMF con Pillow è disponibile solo su Windows")
    im = Image.open(io.BytesIO(dati))
    if dpi is None and altezza:
        # Un solo valore di dpi per x e y: l'EMF può dichiarare dpi diversi nei due versi
        # (rapporto bounds/frame), ma le proporzioni corrette sono quelle del frame fisico.
        dpi_file = im.info.get("dpi", 72)
        dy = dpi_file[1] if isinstance(dpi_file, tuple) else dpi_file
        # +0.5: Pillow tronca le dimensioni a intero
        im.load(dpi=dy * (altezza + 0.5) / im.height)
    elif dpi is not None:
        im.load(dpi=dpi)
    else:
        im.load()
    return im


def nome_file(didascalia: str) -> str:
    """Didascalia -> nome file: caratteri illegali sostituiti da §, punto finale tolto."""
    nome = re.sub(r'[\\/*?<>:"|]', "§", didascalia)
    return re.sub(r"\.$", "", nome)
