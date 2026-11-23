"""
Estrazione delle figure da una relazione RTF esportata da SismiCAD.

Solo parsing, nessuna dipendenza da Pillow.

Struttura attesa (SismiCAD 13):

    {\\pict\\pngblip\\picw719\\pich529 ... <hex>}                vista (PNG o JPEG)
    {\\*\\shppict{\\pict{\\*\\picprop ...}\\emfblip ... <hex>}}     scala colori (EMF), facoltativa
    {\\nonshppict{\\pict\\wmetafile8 ... <hex>}}                 copia WMF di ripiego: ignorata
    Didascalia\\par                                            primo paragrafo non vuoto dopo la figura

Il file è letto con mmap: i dati esadecimali sono copiati in memoria una figura alla volta.
"""

from __future__ import annotations

import binascii
import mmap
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["Figura", "estrai_figure"]


@dataclass
class Figura:
    didascalia: str
    vista: bytes
    formato_vista: str  # 'png' | 'jpeg'
    scala: bytes | None = None
    formato_scala: str | None = None  # 'emf' | 'wmf'
    picw: int | None = None
    pich: int | None = None


# --- tokenizzazione --------------------------------------------------------------------------

# parola di controllo: lettere, parametro numerico facoltativo, uno spazio delimitatore facoltativo.
# Un a capo dopo il parametro NON fa parte del parametro (es. "\picscaley100\r\n8950..."):
# il parametro sono solo le cifre attaccate alla parola.
_RE_PAROLA = re.compile(rb"\\([a-zA-Z]{1,32})(-?\d{1,10})? ?")
_RE_HEX_SIMBOLO = re.compile(rb"\\'([0-9a-fA-F]{2})")
_RE_TESTO = re.compile(rb"[^\\{}\r\n]+")
_RE_A_CAPO = re.compile(rb"[\r\n]+")

# gruppi il cui testo non fa parte del documento
_DESTINAZIONI_IGNORATE = {
    b"fonttbl", b"colortbl", b"stylesheet", b"info", b"listtable", b"listoverridetable",
    b"rsidtbl", b"header", b"headerl", b"headerr", b"headerf", b"footer", b"footerl",
    b"footerr", b"footerf", b"fldinst", b"pntext", b"pntxta", b"pntxtb", b"xmlnstbl",
    b"generator", b"themedata", b"colorschememapping", b"latentstyles", b"datastore",
    b"nonshppict", b"txfielddef", b"filetbl", b"revtbl", b"footnote", b"annotation",
    b"object", b"objdata", b"result",
}
# destinazioni "\*" da NON ignorare
_DESTINAZIONI_STELLA_LETTE = {b"shppict"}

_FORMATI_PICT = {
    b"pngblip": "png",
    b"jpegblip": "jpeg",
    b"emfblip": "emf",
    b"wmetafile": "wmf",
    b"dibitmap": "dib",
    b"wbitmap": "bmp",
    b"macpict": "pict",
    b"pmmetafile": "pmm",
}
FORMATI_VISTA = {"png", "jpeg"}
FORMATI_SCALA = {"emf", "wmf"}

_FINE_PARAGRAFO = {b"par", b"cell", b"row", b"sect", b"page"}
_SIMBOLI_TESTO = {b"tab": "\t", b"line": " ", b"emdash": "\u2014", b"endash": "\u2013",
                  b"lquote": "\u2018", b"rquote": "\u2019", b"ldblquote": "\u201c",
                  b"rdblquote": "\u201d", b"bullet": "\u2022"}

# \fcharsetN -> codepage
_CHARSET_CODEPAGE = {
    0: None, 1: None, 2: "cp1252", 77: "mac_roman", 128: "cp932", 129: "cp949", 130: "cp1361",
    134: "cp936", 136: "cp950", 161: "cp1253", 162: "cp1254", 163: "cp1258", 177: "cp1255",
    178: "cp1256", 186: "cp1257", 204: "cp1251", 222: "cp874", 238: "cp1250",
}


@dataclass
class _Pict:
    livello: int
    formato: str | None = None
    picw: int | None = None
    pich: int | None = None
    pezzi: list = field(default_factory=list)  # pezzi di testo esadecimale
    binario: bytearray | None = None  # dati da \binN


@dataclass
class _Stato:
    ignora: bool = False
    in_fonttbl: bool = False
    font: int | None = None
    uc: int = 1
    pict: _Pict | None = None


def _codepage(cp_documento: str, font: int | None, font_cp: dict) -> str:
    return font_cp.get(font) or cp_documento


def _eventi(dati) -> list:
    """Scorre l'RTF e restituisce la sequenza di eventi:
    ('immagine', formato, bytes, picw, pich) e ('paragrafo', testo)."""
    eventi: list = []
    pila: list[_Stato] = []
    stato = _Stato()
    cp_documento = "cp1252"
    font_cp: dict[int, str] = {}
    font_corrente_tbl: int | None = None

    testo: list[str] = []
    byte_in_sospeso = bytearray()  # sequenze \'xx da decodificare insieme
    da_saltare = 0  # caratteri di ripiego dopo \uN
    stella = False  # visto "\*" all'inizio del gruppo

    def scarica_byte():
        if byte_in_sospeso:
            cp = _codepage(cp_documento, stato.font, font_cp)
            testo.append(byte_in_sospeso.decode(cp, errors="replace"))
            byte_in_sospeso.clear()

    def chiudi_paragrafo():
        scarica_byte()
        t = "".join(testo)
        testo.clear()
        # ricompone eventuali coppie surrogate da \uN
        t = t.encode("utf-16-le", "surrogatepass").decode("utf-16-le", errors="replace")
        eventi.append(("paragrafo", t))

    def chiudi_pict(p: _Pict):
        if p.binario is not None:
            dati_img = bytes(p.binario)
        else:
            esadecimale = b"".join(p.pezzi).translate(None, b" \t\r\n")
            if len(esadecimale) % 2:
                warnings.warn(f"immagine {p.formato}: dati esadecimali di lunghezza dispari, troncati")
                esadecimale = esadecimale[:-1]
            try:
                dati_img = binascii.unhexlify(esadecimale)
            except binascii.Error as e:
                warnings.warn(f"immagine {p.formato}: dati non validi ({e}), saltata")
                return
        eventi.append(("immagine", p.formato, dati_img, p.picw, p.pich))

    n = len(dati)
    i = 0
    livello = 0
    while i < n:
        c = dati[i]
        if c == 0x7B:  # {
            scarica_byte()
            pila.append(stato)
            stato = _Stato(stato.ignora, stato.in_fonttbl, stato.font, stato.uc, stato.pict)
            livello += 1
            stella = False
            i += 1
        elif c == 0x7D:  # }
            scarica_byte()
            p = stato.pict
            if p is not None and p.livello == livello:
                chiudi_pict(p)
            stato = pila.pop() if pila else _Stato()
            livello -= 1
            stella = False
            i += 1
        elif c == 0x5C:  # \
            m = _RE_PAROLA.match(dati, i)
            if m:
                parola, param = m.group(1), m.group(2)
                param = int(param) if param is not None else None
                i = m.end()
                scarica_byte()
                if stella:
                    stella = False
                    if parola not in _DESTINAZIONI_STELLA_LETTE:
                        stato.ignora = True
                if parola == b"bin":
                    lunghezza = param or 0
                    if stato.pict is not None and not stato.ignora:
                        if stato.pict.binario is None:
                            stato.pict.binario = bytearray()
                        stato.pict.binario += dati[i:i + lunghezza]
                    i += lunghezza
                    continue
                if parola in _DESTINAZIONI_IGNORATE:
                    stato.ignora = True
                    if parola == b"fonttbl":
                        stato.in_fonttbl = True
                    continue
                if stato.in_fonttbl:
                    if parola == b"f":
                        font_corrente_tbl = param
                    elif parola == b"fcharset" and font_corrente_tbl is not None:
                        cp = _CHARSET_CODEPAGE.get(param)
                        if cp:
                            font_cp[font_corrente_tbl] = cp
                    continue
                if parola == b"ansicpg" and param:
                    cp_documento = f"cp{param}"
                    continue
                if stato.ignora:
                    continue
                if parola == b"pict":
                    stato.pict = _Pict(livello=livello)
                    continue
                if stato.pict is not None:
                    if parola in _FORMATI_PICT:
                        stato.pict.formato = _FORMATI_PICT[parola]
                    elif parola == b"picw":
                        stato.pict.picw = param
                    elif parola == b"pich":
                        stato.pict.pich = param
                    continue
                if parola == b"f":
                    stato.font = param
                elif parola == b"uc":
                    stato.uc = param or 0
                elif parola == b"u":
                    v = param or 0
                    if v < 0:
                        v += 65536
                    testo.append(chr(v))
                    da_saltare = stato.uc
                elif parola in _FINE_PARAGRAFO:
                    chiudi_paragrafo()
                    da_saltare = 0
                elif parola in _SIMBOLI_TESTO:
                    testo.append(_SIMBOLI_TESTO[parola])
                continue
            # simboli di controllo
            if i + 1 >= n:
                break
            s = dati[i + 1]
            if s == 0x27:  # \'xx
                m = _RE_HEX_SIMBOLO.match(dati, i)
                if m:
                    i = m.end()
                    if stato.ignora or stato.pict is not None:
                        continue
                    if da_saltare:
                        da_saltare -= 1
                        continue
                    byte_in_sospeso.append(int(m.group(1), 16))
                    continue
                i += 2
                continue
            i += 2
            if s == 0x2A:  # \*
                stella = True
                continue
            if stato.ignora or stato.pict is not None:
                continue
            scarica_byte()
            if s in (0x5C, 0x7B, 0x7D):  # \\ \{ \}
                if da_saltare:
                    da_saltare -= 1
                else:
                    testo.append(chr(s))
            elif s == 0x7E:  # \~ spazio non divisibile
                testo.append("\u00a0")
            elif s == 0x5F:  # \_ trattino non divisibile
                testo.append("\u2011")
            elif s in (0x0D, 0x0A):  # "\" + a capo = \par
                chiudi_paragrafo()
            # \- e altri simboli: ignorati
        elif c in (0x0D, 0x0A):
            i = _RE_A_CAPO.match(dati, i).end()
        else:
            m = _RE_TESTO.match(dati, i)
            i = m.end()
            if stato.pict is not None and not stato.ignora:
                stato.pict.pezzi.append(m.group(0))
                continue
            if stato.ignora:
                continue
            scarica_byte()
            t = m.group(0)
            if da_saltare:
                salto = min(da_saltare, len(t))
                t = t[salto:]
                da_saltare -= salto
            if t:
                testo.append(t.decode(_codepage(cp_documento, stato.font, font_cp), errors="replace"))
    scarica_byte()
    if testo:
        chiudi_paragrafo()
    return eventi


def _pulisci(testo: str) -> str:
    return " ".join(testo.replace("\u00a0", " ").split())


def estrai_figure(path) -> list[Figura]:
    """Restituisce le figure dell'RTF nell'ordine in cui compaiono.

    Una figura è una vista raster (PNG/JPEG), eventualmente seguita da una scala vettoriale
    (EMF/WMF), e ha per didascalia il primo paragrafo non vuoto che la segue.
    Una figura senza didascalia (seguita direttamente da un'altra vista) ha didascalia ''.
    """
    path = Path(path)
    with open(path, "rb") as f:
        if path.stat().st_size == 0:
            return []
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as dati:
            if not dati[:5] == b"{\\rtf":
                raise ValueError(f"{path} non è un file RTF")
            eventi = _eventi(dati)

    figure: list[Figura] = []
    corrente: Figura | None = None
    for ev in eventi:
        if ev[0] == "immagine":
            _, formato, dati_img, picw, pich = ev
            if formato in FORMATI_VISTA:
                if corrente is not None:
                    figure.append(corrente)
                corrente = Figura("", dati_img, formato, picw=picw, pich=pich)
            elif formato in FORMATI_SCALA:
                if corrente is not None and corrente.scala is None:
                    corrente.scala = dati_img
                    corrente.formato_scala = formato
                else:
                    warnings.warn(f"immagine {formato} senza vista che la preceda: saltata")
            else:
                warnings.warn(f"immagine in formato non gestito ({formato}): saltata")
        else:
            testo = _pulisci(ev[1])
            if testo and corrente is not None:
                corrente.didascalia = testo
                figure.append(corrente)
                corrente = None
    if corrente is not None:
        figure.append(corrente)
    return figure
