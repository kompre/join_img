#%%
import sys
from PIL import Image
import os, inspect
import re
import html
import io
import warnings
from collections import Counter
from pathlib import Path

import click

from .rtf import estrai_figure
from .unisci import EMF_SUPPORTATO, apri_scala, nome_file, unisci

# %% lettura immagini
# si determina la directory dalla quale si avvia lo script
# cd = os.path.dirname(os.path.abspath(inspect.getfile(inspect.currentframe())))

# lista delle estensioni comuni per file di immagini

extensions = list(Image.registered_extensions().keys())
save_ext = 'png'

@click.command()
@click.argument('source')
@click.option('--destination', '-d', default='.', help='percorso di salvataggio dei file uniti')
@click.option('--dir_name', '-n', default=None, help='sovrascrive il nome di default della cartella di salvataggio (nome del file html)')
@click.option('--keep_files', '-k', is_flag=True, default=False, help='cancella i file originali')
def join_img_html(source, destination, dir_name=None, keep_files=False):
    """
    # Unione di immagini

    Lo script unisce le immagini presenti nella cartella in un'unica immagine per essere importata facilemnte in un file .odt 
 
    ## Requisiti:
    
    È necessario esportare nella cartella la relazione come html:

        - è presente un file html del tipo "Relazione <nome>.html"

        - serie di immagini "image_<id>.<ext>"


    ## Funzioni:

    - Lettura del file html, da cui:

        - si estraggono i nomi delle immagini presenti

        - si estrae la didascalia corrispondente alle immagini

    - Unione delle immagini:

        - le immagini con lo stesso indice sono unite in un unico file tipo png

    - Salvataggio immagini:

        - le immagini sono salvate in directory di livello superiore

        - si crea nuova cartella basata sul <nome> del file html

        - si salvano le immagini con la didascalia come nome

    
    """

    
    
    # ritorna lista di di DirEntry (name, path, is_file, is_dir)
    fl = list(os.scandir(source))

    # ci sarà sempre un solo file html nella cartella alla volta perché altrimenti i file delle immagini sono riscritti
    try:
        file_html = list(filter(lambda f: re.search('html$', f.name), fl))[0]
    except IndexError:
        print('Nessun file html nella cartella')
        sys.exit()

    if dir_name:
        new_dir = dir_name
    else:
        new_dir, _ = os.path.splitext(file_html.name)
    
    save_path = os.path.join(destination, new_dir)

    if not os.path.exists(save_path):
        os.makedirs(save_path)
 
    # lista di file utilizzati
    file_list = [file_html.path]


    """
    Esportando direttamente in HTML dal SismiCAD, si creano delle coppie di immagini con lo schema seguente:

        - "image_{}.gif": Scala dei valori
        - "image_{}.jpg": Vista

    Si manipola la lista in modo tale che la *vista* preceda la *scala dei valori*
    """

    with open(file_html) as f:
        body = f.read()

    """
    le immagini nel file html sono definite in questo modo:

        <a href="#mark_6"></a><div class="ff12">
        <img src="image_6.jpg" border="0" alt="Immagine esportata" />
        </div>
        <div class="ff12"> </div>
        <div class="ff12">
        <img src="image_1.gif" border="0" alt="Immagine esportata" />
        </div>
        <br/>
        <div class="ff13">
        <div class="ff13">Sollecitazioni gusci Foo massime</div>
        </div>
        <br/>

    """

    jpg_gif = list(re.finditer(r'(?<=img src=")(\S+)(?=")', body)) # lista di re.match object
    # print(jpg_gif)
    """
    la lista è composta da file tipo jpg e file tipo gif (scala valori)
    si suddivide la lista_img in lista di jpg e lista di gif
    un jpg precede sempre una gif, pertanto si poppa il primo elemento della lista gif per traslare tutti gli elementi di uno;
    le liste sono unite e le righe vuote sono eliminate dalla lista finale

    
    """
    jpg = []
    gif = []
    
    for img in jpg_gif:
        if os.path.splitext(img.group(0))[1] == '.jpg':
            jpg.append(img)
            gif.append(None)
        else:
            jpg.append(None)
            gif.append(img)
    
    """
    la lista gif è traslata di 1 rispetto a jpg in quanto un'immagine tipo gif segue sempre la jpg: 
        1. pop il primo elemento della lista gif in quanto None per allinearla alla jpg;
        2. aggiungo un none in coda alla lista gif per eguagliare la lunghezza della lista jpg
    """
    gif.pop(0)
    gif.append(None)


    # filtro solo le coppie con jpg esistente
    jpg_gif = list(filter(lambda x: x[0], zip(jpg, gif)))


    print("nuovo file aggiunto in :")
    for img in jpg_gif:
       
        # estrazione didascalia
        """
        si cerca il primo match della stringa "ff13" dall'ultima posizione del gruppo corrente
        """
        index = img[0].span()[-1]
        try:
            didascalia = html.unescape(re.search('(?<="ff13">)(.+)(?=<)', body[index:]).group(0))
        except AttributeError:
            didascalia = img[0].group(0)

        # Pulizia dei caratteri illegali per salvataggio file e rimozione del punto finale
        didascalia = nome_file(didascalia)

        # apre le immagini in source e salva la lista dei file corrispondenti
        images = []
        for i in img:
            if i:
                img_path = os.path.join(source, i.group(0))
                images.append(Image.open(img_path))
                file_list.append(img_path)

        new_im = unisci(images)
        # chiude i file sorgente (le GIF restano aperte e su Windows non si potrebbero cancellare)
        for im in images:
            im.close()

        # salvataggio dell'immagine
        new_path = os.path.join(save_path, f'{didascalia}.{save_ext}')
        new_im.save(new_path)
        print(new_path)

    if not keep_files:
        for f in file_list:
            os.remove(f)


@click.command()
@click.argument('source', type=click.Path(exists=True, path_type=Path))
@click.option('--destination', '-d', default=None, type=click.Path(file_okay=False, path_type=Path),
              help="percorso di salvataggio (default: cartella dell'RTF)")
@click.option('--dir_name', '-n', default=None,
              help="sovrascrive il nome della cartella di salvataggio (default: nome dell'RTF)")
@click.option('--dpi-scala', type=click.FloatRange(min=1), default=None,
              help="risoluzione della scala colori EMF (default: alta quanto la vista)")
@click.option('--elenco', is_flag=True, default=False,
              help="stampa figure e didascalie senza scrivere file")
@click.option('--emf-grezzo', is_flag=True, default=False,
              help="salva anche la scala EMF originale accanto all'immagine (<nome>.scala.emf)")
def join_img_rtf(source, destination, dir_name, dpi_scala, elenco, emf_grezzo):
    """
    Estrae le figure da una relazione RTF di SismiCAD e unisce vista e scala colori in un PNG.

    SOURCE è un file RTF o una cartella: se la cartella contiene più RTF si sceglie da un menu
    quale elaborare (oppure "all": tutti, una cartella per file).

    Ogni figura è salvata in <DESTINAZIONE>/<NOME>/<didascalia>.png. Le didascalie ripetute
    prendono il suffisso " (2)", " (3)"...; le figure senza didascalia si chiamano figura_<n>.
    L'RTF non viene modificato né cancellato.
    """
    if source.is_dir():
        file_rtf = _scegli_rtf(source)
    else:
        file_rtf = [source]

    if len(file_rtf) > 1 and dir_name:
        click.echo("avviso: -n/--dir_name ignorato con più file: ogni RTF va nella cartella col suo nome",
                   err=True)
        dir_name = None

    for k, rtf in enumerate(file_rtf):
        if len(file_rtf) > 1:
            click.echo(("\n" if k else "") + f"=== {rtf.name}")
        _elabora_rtf(rtf, destination, dir_name, dpi_scala, elenco, emf_grezzo)


def _scegli_rtf(cartella: Path) -> list[Path]:
    """RTF della cartella da elaborare: quello unico, oppure la scelta dell'utente da menu."""
    trovati = sorted((p for p in cartella.iterdir() if p.is_file() and p.suffix.lower() == ".rtf"),
                     key=lambda p: p.name.casefold())
    if not trovati:
        raise click.UsageError(f"nessun file RTF in {cartella}")
    if len(trovati) == 1:
        return trovati

    click.echo(f"Più file RTF in {cartella}:")
    for n, p in enumerate(trovati, start=1):
        click.echo(f"  {n}) {p.name}")
    n_all = len(trovati) + 1
    click.echo(f"  {n_all}) all (tutti, una cartella per file)")

    while True:
        scelta = click.prompt(f"Scelta [1-{n_all}, all]", type=str).strip().casefold()
        if scelta in ("all", str(n_all)):
            return trovati
        if scelta.isdigit() and 1 <= int(scelta) <= len(trovati):
            return [trovati[int(scelta) - 1]]
        click.echo(f"Scelta non valida: indicare un numero da 1 a {n_all} oppure 'all'", err=True)


def _elabora_rtf(source: Path, destination, dir_name, dpi_scala, elenco, emf_grezzo):
    with warnings.catch_warnings(record=True) as avvisi:
        warnings.simplefilter("always")
        figure = estrai_figure(source)
    # avvisi uguali raggruppati (una relazione completa può averne migliaia)
    for messaggio, volte in Counter(str(a.message) for a in avvisi).items():
        click.echo(f"avviso: {messaggio}" + (f" (x{volte})" if volte > 1 else ""), err=True)

    if not figure:
        click.echo("Nessuna figura nel file RTF")
        return

    # nomi dei file: didascalia ripulita, suffisso per i duplicati (confronto senza maiuscole: Windows)
    nomi = []
    usati: set[str] = set()
    ripetute = []
    for n, fig in enumerate(figure, start=1):
        base = nome_file(fig.didascalia) if fig.didascalia else f"figura_{n}"
        nome, k = base, 1
        while nome.casefold() in usati:
            k += 1
            nome = f"{base} ({k})"
        if k > 1:
            ripetute.append((fig.didascalia, nome))
        usati.add(nome.casefold())
        nomi.append(nome)

    if elenco:
        for n, (fig, nome) in enumerate(zip(figure, nomi), start=1):
            scala = f" + scala {fig.formato_scala}" if fig.scala else ""
            click.echo(f"{n:3d}. [{fig.formato_vista}{scala}] {fig.didascalia or '(senza didascalia)'}"
                       f"  ->  {nome}.png")
        _riepilogo(figure, ripetute)
        return

    if destination is None:
        destination = source.parent
    cartella = destination / (dir_name or source.stem)
    cartella.mkdir(parents=True, exist_ok=True)

    if not EMF_SUPPORTATO and any(f.scala for f in figure):
        click.echo("avviso: la resa delle scale EMF è possibile solo su Windows: "
                   "si salvano le sole viste" + (" e gli EMF originali" if emf_grezzo else
                                                 " (usare --emf-grezzo per salvare anche gli EMF)"),
                   err=True)

    for fig, nome in zip(figure, nomi):
        vista = Image.open(io.BytesIO(fig.vista))
        immagini = [vista]
        if fig.scala and EMF_SUPPORTATO:
            try:
                immagini.append(apri_scala(fig.scala, altezza=vista.height, dpi=dpi_scala))
            except Exception as e:  # EMF non leggibile: si salva la vista da sola
                click.echo(f"avviso: scala di '{nome}' non leggibile ({e}): salvata la sola vista", err=True)
        percorso = cartella / f"{nome}.{save_ext}"
        unisci(immagini, sfondo=(255, 255, 255)).save(percorso)
        click.echo(str(percorso))
        if fig.scala and emf_grezzo:
            (cartella / f"{nome}.scala.{fig.formato_scala}").write_bytes(fig.scala)

    for didascalia, nome in ripetute:
        click.echo(f"avviso: didascalia ripetuta '{didascalia}' salvata come '{nome}.{save_ext}'", err=True)
    _riepilogo(figure, ripetute)


def _riepilogo(figure, ripetute):
    con_scala = sum(1 for f in figure if f.scala)
    senza_didascalia = sum(1 for f in figure if not f.didascalia)
    testo = f"{len(figure)} figure, {con_scala} con scala, {len(ripetute)} didascalie ripetute"
    if senza_didascalia:
        testo += f", {senza_didascalia} senza didascalia"
    click.echo(testo)


#%% DEBUG
if __name__ == '__main__':
    join_img_html(['.', '-k'])

# %%
