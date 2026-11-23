# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

CLI tools that extract the figures of a SismiCAD (structural engineering software) report and join each
view with its colour scale into a single PNG, for easy import into LibreOffice Writer or Quarto documents.

- `join_img_rtf`: reads the RTF report directly (PNG views + EMF colour scales embedded in the RTF).
- `join_img_html`: reads an HTML export folder (JPG views + GIF scale legends).

## Package Management

This project uses **uv** for dependency management (not pip):

- Install dependencies: `uv sync`
- Run CLI commands: `uv run join_img_rtf <file.rtf>`, `uv run join_img_html <source_directory>`
- Run tests: `uv run pytest`
- Add dependencies: `uv add <package>` (never edit pyproject.toml directly for dependencies)
- Python: Pillow in `uv.lock` has no wheels for Python 3.15; use `--python 3.13` if uv picks 3.15.

## Project Structure

- **src layout**: Code is in `src/join_img_html/`
- `rtf.py`: RTF parser, `estrai_figure(path) -> list[Figura]`. Pure parsing, no Pillow dependency.
- `unisci.py`: horizontal joining (`unisci`), EMF rendering (`apri_scala`), caption -> file name (`nome_file`).
- `main.py`: the two click commands.
- **Entry points** in `pyproject.toml`: `join_img_html.main:join_img_html`, `join_img_html.main:join_img_rtf`
- `tests/`: pytest; `tests/dati/campione.rtf` is derived from a real SismiCAD report (structure, EMF scale,
  WMF fallback, `\u176` in a caption) with the model views replaced by synthetic PNGs (`vista_<n>.png`).
  `tests/dati/**` is marked binary in `.gitattributes` to keep the exact bytes.

## join_img_rtf: RTF structure (SismiCAD 13)

Scope: SismiCAD **custom reports** ("Relazione Personalizzata", figures only). Full/default reports are not
supported (standalone WMF/EMF drawings, JPEG views without scales, section titles taken as captions).

- View: `{\pict\pngblip\picw719\pich529 ... <hex>}` (PNG; JPEG also accepted).
- Scale: `{\*\shppict{\pict{\*\picprop ...}\emfblip ... <hex>}}` (EMF), followed by
  `{\nonshppict{\pict\wmetafile8 ... <hex>}}` (WMF fallback, ignored).
- Caption: first non-empty paragraph after the figure; bookmarks (`\*\bkmkstart`) are ignored.
- The parser is a token scanner over an mmap of the file (groups, control words, text); destinations such
  as `fonttbl`, `info`, headers/footers, `nonshppict` and any `\*` group except `shppict` are skipped.
  Text: `\'xx` decoded with the font's `\fcharset` code page (default cp1252), `\uN` + `\ucN` fallback.
- EMF scale is rendered with Pillow (Windows only) at a single dpi chosen so that its height equals the
  view height (EMF files may declare different x/y dpi: using both would distort the aspect ratio).
- Output: RGB PNG on white background. Repeated captions get ` (2)`, ` (3)`...; never overwrite within a run.
  The RTF is never deleted.

## join_img_html: Core Algorithm

1. **HTML parsing**: Extracts image references using regex pattern `(?<=img src=")(\S+)(?=")`
2. **Image pairing**: Pairs JPG files (views) with subsequent GIF files (value scales)
   - GIF list is shifted by 1 position to align with JPG list
   - Only pairs with existing JPG are processed
3. **Caption extraction**: Finds captions in HTML using pattern `(?<="ff13">)(.+)(?=<)` after each image pair
4. **Image joining**: `unisci(images)` with no background: RGBA canvas, images pasted without mask
5. **Output**: Saves to destination directory with sanitized caption as filename (illegal filename chars replaced with §)
   - Repeated captions overwrite each other (known limitation; `join_img_rtf` avoids it)

## CLI Usage

```bash
join_img_rtf SOURCE [OPTIONS]           # SOURCE: RTF file or folder (menu if >1 RTF, last item "all")
  -d, --destination PATH  # Output directory (default: folder of the RTF)
  -n, --dir_name TEXT     # Output folder name (default: RTF file name)
  --dpi-scala FLOAT       # Render EMF scale at this dpi (default: same height as the view)
  --elenco                # List figures and captions, write nothing
  --emf-grezzo            # Also save the raw EMF scale next to the PNG

join_img_html SOURCE [OPTIONS]
  -d, --destination TEXT  # Output directory (default: current directory)
  -n, --dir_name TEXT     # Override output folder name (default: HTML filename)
  -k, --keep_files        # Keep original files (default: deletes them)
```

## Important Implementation Notes

- Caption sanitization replaces `[\\/*?<>:"|]` with § symbol; trailing period removed
- Output format is always PNG (`save_ext = 'png'`)
- `join_img_html`: by default, original HTML and image files are **deleted** after processing (use `-k` to preserve)
