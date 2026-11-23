"""Test di unione immagini e dei comandi join_img_rtf / join_img_html."""

import shutil
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from PIL import Image

from join_img_html.main import join_img_html, join_img_rtf
from join_img_html.unisci import nome_file, unisci

DATI = Path(__file__).parent / "dati"
def apri(p):
    with Image.open(p) as im:
        im.load()
    return im


solo_windows = pytest.mark.skipif(sys.platform != "win32", reason="EMF renderizzati solo su Windows")


# --- unisci ----------------------------------------------------------------------------------

def test_unisci_storico_rgba_trasparente():
    a = Image.new("RGB", (10, 20), (255, 0, 0))
    b = Image.new("RGB", (5, 10), (0, 0, 255))
    u = unisci([a, b])
    assert u.mode == "RGBA" and u.size == (15, 20)
    assert u.getpixel((12, 15)) == (0, 0, 0, 0)
    assert u.getpixel((12, 5)) == (0, 0, 255, 255)


def test_unisci_sfondo_bianco_compone_trasparenze():
    a = Image.new("RGBA", (10, 20), (255, 0, 0, 0))  # tutto trasparente
    b = Image.new("RGB", (5, 10), (0, 0, 255))
    u = unisci([a, b], sfondo=(255, 255, 255))
    assert u.mode == "RGB" and u.size == (15, 20)
    assert u.getpixel((2, 2)) == (255, 255, 255)
    assert u.getpixel((12, 15)) == (255, 255, 255)
    assert u.getpixel((12, 5)) == (0, 0, 255)


def test_nome_file():
    assert nome_file('Punto 6/24: "a"?.') == "Punto 6§24§ §a§§"


# --- join_img_rtf ----------------------------------------------------------------------------

def esegui(*args):
    r = CliRunner().invoke(join_img_rtf, [str(a) for a in args], catch_exceptions=False)
    assert r.exit_code == 0, r.output
    return r


def test_elenco_non_scrive_file(tmp_path):
    rtf = tmp_path / "rel.rtf"
    shutil.copy(DATI / "campione.rtf", rtf)
    r = esegui(rtf, "--elenco")
    assert "Modello non lineare (2).png" in r.output
    assert "3 figure, 1 con scala, 1 didascalie ripetute" in r.output
    assert sorted(p.name for p in tmp_path.iterdir()) == ["rel.rtf"]


# --- SOURCE cartella: menu di scelta ------------------------------------------------------------

def cartella_con_rtf(tmp_path, *nomi):
    for n in nomi:
        shutil.copy(DATI / "campione.rtf", tmp_path / n)
    return tmp_path


def invoca(args, input=None):
    r = CliRunner().invoke(join_img_rtf, [str(a) for a in args], input=input, catch_exceptions=False)
    return r


def test_cartella_con_un_rtf_niente_menu(tmp_path):
    c = cartella_con_rtf(tmp_path, "unico.rtf")
    r = invoca([c, "--elenco"])
    assert r.exit_code == 0, r.output
    assert "Scelta" not in r.output
    assert "3 figure" in r.output


def test_cartella_senza_rtf(tmp_path):
    (tmp_path / "nota.txt").write_text("x")
    r = invoca([tmp_path])
    assert r.exit_code == 2
    assert "nessun file RTF" in r.output


def test_menu_scelta_singola(tmp_path):
    c = cartella_con_rtf(tmp_path, "b.rtf", "a.RTF")
    r = invoca([c, "--elenco"], input="2\n")
    assert r.exit_code == 0, r.output
    # ordine alfabetico, "all" in fondo
    assert "1) a.RTF" in r.output and "2) b.rtf" in r.output and "3) all" in r.output
    assert "=== " not in r.output  # un solo file elaborato
    assert r.output.count("3 figure") == 1


def test_menu_all_e_scelta_non_valida(tmp_path):
    c = cartella_con_rtf(tmp_path, "a.rtf", "b.rtf")
    r = invoca([c, "--elenco"], input="9\nall\n")
    assert r.exit_code == 0, r.output
    assert "Scelta non valida" in r.output
    assert "=== a.rtf" in r.output and "=== b.rtf" in r.output
    assert r.output.count("3 figure") == 2


def test_menu_all_con_numero(tmp_path):
    c = cartella_con_rtf(tmp_path, "a.rtf", "b.rtf")
    r = invoca([c, "--elenco"], input="3\n")
    assert r.exit_code == 0, r.output
    assert r.output.count("3 figure") == 2


@solo_windows
def test_all_una_cartella_per_file_e_n_ignorato(tmp_path):
    (tmp_path / "src").mkdir()
    c = cartella_con_rtf(tmp_path / "src", "a.rtf", "b.rtf")
    r = invoca([c, "-d", tmp_path / "out", "-n", "stesso"], input="all\n")
    assert r.exit_code == 0, r.output
    assert "-n/--dir_name ignorato" in r.output
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["a", "b"]
    assert len(list((tmp_path / "out" / "a").glob("*.png"))) == 3


@solo_windows
def test_unione_con_scala(tmp_path):
    rtf = tmp_path / "rel.rtf"
    shutil.copy(DATI / "campione.rtf", rtf)
    r = esegui(rtf)
    cartella = tmp_path / "rel"
    nomi = sorted(p.name for p in cartella.iterdir())
    assert nomi == ["Modello non lineare (2).png", "Modello non lineare.png",
                    "Spostamenti in 1° modo di vibrare.png"]
    assert "didascalia ripetuta" in r.output
    assert rtf.exists()  # l'RTF non si cancella

    vista = apri(DATI / "vista_3.png")
    unita = apri(cartella / "Spostamenti in 1° modo di vibrare.png")
    assert unita.mode == "RGB"
    assert unita.height == vista.height  # scala alta quanto la vista
    assert unita.width > vista.width
    # la parte sinistra è la vista composta su bianco
    attesa = Image.new("RGB", vista.size, (255, 255, 255))
    attesa.paste(vista, (0, 0), vista)
    assert unita.crop((0, 0) + vista.size).tobytes() == attesa.tobytes()

    sola_vista = apri(cartella / "Modello non lineare.png")
    assert sola_vista.size == apri(DATI / "vista_1.png").size


@solo_windows
def test_dpi_scala_ed_emf_grezzo(tmp_path):
    rtf = tmp_path / "rel.rtf"
    shutil.copy(DATI / "campione.rtf", rtf)
    esegui(rtf, "-d", tmp_path / "out", "-n", "figure", "--dpi-scala", 300, "--emf-grezzo")
    cartella = tmp_path / "out" / "figure"
    unita = apri(cartella / "Spostamenti in 1° modo di vibrare.png")
    assert unita.height > 529  # scala a 300 dpi più alta della vista
    emf = (cartella / "Spostamenti in 1° modo di vibrare.scala.emf").read_bytes()
    assert emf[40:44] == b" EMF"


# --- join_img_html: comportamento invariato ----------------------------------------------------

def test_join_img_html(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    Image.new("RGB", (30, 20), (255, 0, 0)).save(src / "image_1.jpg")
    Image.new("P", (6, 12)).save(src / "image_1.gif")
    Image.new("RGB", (30, 20), (0, 255, 0)).save(src / "image_2.jpg")
    (src / "Relazione prova.html").write_text(
        '<img src="image_1.jpg" border="0" />\n<img src="image_1.gif" border="0" />\n'
        '<div class="ff13">Vista uno: a/b.</div>\n'
        '<img src="image_2.jpg" border="0" />\n<div class="ff13">Vista due</div>\n'
    )
    out = tmp_path / "out"
    r = CliRunner().invoke(join_img_html, [str(src), "-d", str(out)], catch_exceptions=False)
    assert r.exit_code == 0, r.output
    cartella = out / "Relazione prova"
    uno = apri(cartella / "Vista uno§ a§b.png")
    assert uno.mode == "RGBA" and uno.size == (36, 20)
    assert uno.getpixel((33, 15)) == (0, 0, 0, 0)  # sotto la gif: trasparente come prima
    assert apri(cartella / "Vista due.png").size == (30, 20)
    assert list(src.iterdir()) == []  # senza -k i sorgenti sono cancellati
