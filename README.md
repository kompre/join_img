# join_img
script that joins paired images in one image for easy import in LO writer

Due comandi per ottenere le figure di una relazione SismiCAD come PNG (vista + scala colori affiancate),
pronte per LibreOffice Writer o Quarto:

- `join_img_rtf`: legge direttamente la relazione **RTF** (consigliato);
- `join_img_html`: legge la cartella dell'export **HTML** (immagini `image_<n>.jpg` + `image_<n>.gif`).

to install from terminal:

```
uv sync
```

or for development with editable install:

```
uv pip install -e .
```

per avere i comandi disponibili in qualsiasi cartella:

```
uv tool install --editable .
```

## join_img_rtf

```
join_img_rtf SOURCE [-d DESTINAZIONE] [-n NOME_CARTELLA] [--dpi-scala N] [--elenco] [--emf-grezzo]
```

- Da usare con le **relazioni personalizzate** (sole figure). Le relazioni predefinite/complete contengono
  anche schemi e immagini vettoriali non abbinate a una vista e titoli scambiati per didascalie: non supportate.
- `SOURCE` è un file RTF oppure una cartella. Se la cartella contiene un solo RTF si usa quello; se ne
  contiene più di uno compare un menu numerato da cui scegliere il file, oppure `all` (ultima voce) per
  elaborarli tutti, ciascuno nella cartella col proprio nome (`-n` in quel caso è ignorato).

- Salva ogni figura in `DESTINAZIONE/NOME_CARTELLA/<didascalia>.png` (default: cartella dell'RTF e nome
  dell'RTF senza estensione).
- Didascalie ripetute: suffisso ` (2)`, ` (3)`... con avviso (l'export HTML invece le sovrascrive).
- Figure senza didascalia: `figura_<n>`.
- `--elenco`: stampa figure e didascalie senza scrivere file.
- `--dpi-scala N`: renderizza la scala colori (EMF, vettoriale) a N dpi; senza opzione è alta quanto la vista.
- `--emf-grezzo`: salva anche la scala EMF originale (`<didascalia>.scala.emf`).
- L'RTF non viene modificato né cancellato.
- Le scale EMF si renderizzano solo su Windows; altrove si salva la sola vista.

## join_img_html

```
join_img_html CARTELLA [-d DESTINAZIONE] [-n NOME_CARTELLA] [-k]
```

Attenzione: senza `-k` l'HTML e le immagini di partenza vengono **cancellati**.

## Test

```
uv run pytest
```
