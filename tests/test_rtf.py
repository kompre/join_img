"""Test del parser RTF (nessuna dipendenza da Pillow)."""

import binascii
import warnings
from pathlib import Path

import pytest

from join_img_html.rtf import estrai_figure

DATI = Path(__file__).parent / "dati"
CAMPIONE = DATI / "campione.rtf"


def scrivi(tmp_path, corpo: bytes, nome="prova.rtf") -> Path:
    p = tmp_path / nome
    p.write_bytes(b"{\\rtf1\\ansi\\deff0{\\fonttbl{\\f1\\fnil\\fcharset0 Arial;}}\r\n" + corpo + b"}")
    return p


def pict(formato: bytes, dati: bytes, a_capo=True) -> bytes:
    hx = binascii.hexlify(dati).upper()
    sep = b"\r\n" if a_capo else b" "
    return b"{\\pict\\" + formato + b"\\picw10\\pich20\\picscalex100\\picscaley100" + sep + hx + b"}"


PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(40))
JPG = b"\xff\xd8\xff\xe0" + bytes(range(30))
EMF = b"\x01\x00\x00\x00" + bytes(range(50))
WMF = b"\xd7\xcd\xc6\x9a" + bytes(range(20))


# --- campione ricavato dalla relazione di Plava -------------------------------------------

def test_campione_figure_e_didascalie():
    figure = estrai_figure(CAMPIONE)
    assert [f.didascalia for f in figure] == [
        "Modello non lineare",
        "Modello non lineare",
        "Spostamenti in 1° modo di vibrare",
    ]


def test_campione_viste_uguali_ai_png_incorporati():
    figure = estrai_figure(CAMPIONE)
    for k, f in enumerate(figure, start=1):
        assert f.formato_vista == "png"
        assert f.vista == (DATI / f"vista_{k}.png").read_bytes()


def test_campione_scala_emf_e_wmf_di_ripiego_ignorato():
    figure = estrai_figure(CAMPIONE)
    assert [f.scala is not None for f in figure] == [False, False, True]
    f = figure[2]
    assert f.formato_scala == "emf"
    # intestazione EMF: tipo record 1 e firma " EMF" all'offset 40
    assert f.scala[:4] == b"\x01\x00\x00\x00"
    assert f.scala[40:44] == b" EMF"


def test_campione_dimensioni_pict():
    figure = estrai_figure(CAMPIONE)
    assert (figure[0].picw, figure[0].pich) == (719, 529)
    assert (figure[2].picw, figure[2].pich) == (444, 529)


# --- casi particolari ------------------------------------------------------------------------

def test_parametro_seguito_da_a_capo_e_hex(tmp_path):
    # "\picscaley100" + a capo + dati che iniziano con cifre: il parametro resta 100
    p = scrivi(tmp_path, pict(b"pngblip", b"\x12\x34" + PNG) + b"{Didascalia\\par}")
    (f,) = estrai_figure(p)
    assert f.vista == b"\x12\x34" + PNG


def test_jpeg_e_parametro_con_spazio(tmp_path):
    p = scrivi(tmp_path, pict(b"jpegblip", JPG, a_capo=False) + b"{\\par}{Vista jpeg\\par}")
    (f,) = estrai_figure(p)
    assert f.formato_vista == "jpeg"
    assert f.vista == JPG
    assert f.didascalia == "Vista jpeg"


def test_figura_senza_didascalia(tmp_path):
    p = scrivi(tmp_path, pict(b"pngblip", PNG) + b"{\\par}" + pict(b"pngblip", PNG) + b"{Seconda\\par}")
    figure = estrai_figure(p)
    assert [f.didascalia for f in figure] == ["", "Seconda"]


def test_ultima_figura_senza_didascalia(tmp_path):
    p = scrivi(tmp_path, pict(b"pngblip", PNG))
    (f,) = estrai_figure(p)
    assert f.didascalia == ""


def test_testo_prima_della_figura_ignorato(tmp_path):
    p = scrivi(tmp_path, b"{Titolo\\par}" + pict(b"pngblip", PNG) + b"{Didascalia\\par}")
    assert [f.didascalia for f in estrai_figure(p)] == ["Didascalia"]


def test_codifiche_testo(tmp_path):
    corpo = (pict(b"pngblip", PNG)
             + b"{Verifica a taglio \\'e8 \\u8805? 1\\~kN \\{x\\} \\\\ fine.\\par}")
    p = scrivi(tmp_path, corpo)
    (f,) = estrai_figure(p)
    assert f.didascalia == "Verifica a taglio è ≥ 1 kN {x} \\ fine."


def test_codepage_del_font(tmp_path):
    p = tmp_path / "greco.rtf"
    p.write_bytes(b"{\\rtf1\\ansi{\\fonttbl{\\f1\\fnil\\fcharset0 Arial;}{\\f4\\fnil\\fcharset161 Greek;}}"
                  + pict(b"pngblip", PNG) + b"{\\f4 \\'e1\\f1  = 2\\par}}")
    (f,) = estrai_figure(p)
    assert f.didascalia == "α = 2"


def test_segnalibri_e_campi_ignorati(tmp_path):
    corpo = (b"{\\*\\bkmkstart mark_1}{\\txfielddef{\\*\\txfieldstart}{\\*\\txfieldtext {\\*\\txfieldend}}}"
             b"{\\*\\bkmkend mark_1}" + pict(b"pngblip", PNG)
             + b"{Figura {\\*\\bkmkstart x}{\\*\\bkmkend x}uno\\par}")
    p = scrivi(tmp_path, corpo)
    assert [f.didascalia for f in estrai_figure(p)] == ["Figura uno"]


def test_shppict_letto_nonshppict_ignorato(tmp_path):
    corpo = (pict(b"pngblip", PNG)
             + b"{{\\*\\shppict{\\pict{\\*\\picprop{\\sp{\\sn shapeType}{\\sv 75}}}\\emfblip\r\n"
             + binascii.hexlify(EMF) + b"}}"
             + b"{\\nonshppict" + pict(b"wmetafile8", WMF) + b"}}"
             + b"{Scala\\par}")
    p = scrivi(tmp_path, corpo)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        (f,) = estrai_figure(p)
    assert f.scala == EMF and f.formato_scala == "emf"


def test_dati_bin(tmp_path):
    corpo = b"{\\pict\\pngblip\\picw1\\pich1\\bin%d " % len(PNG) + PNG + b"}{Binaria\\par}"
    p = scrivi(tmp_path, corpo)
    (f,) = estrai_figure(p)
    assert f.vista == PNG


def test_formato_non_gestito_saltato(tmp_path):
    p = scrivi(tmp_path, pict(b"dibitmap0", b"\x00" * 8) + b"{Dib\\par}")
    with pytest.warns(UserWarning, match="non gestito"):
        assert estrai_figure(p) == []


def test_non_rtf(tmp_path):
    p = tmp_path / "x.rtf"
    p.write_bytes(b"ciao")
    with pytest.raises(ValueError):
        estrai_figure(p)


def test_file_vuoto(tmp_path):
    p = tmp_path / "x.rtf"
    p.write_bytes(b"")
    assert estrai_figure(p) == []
