# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a CLI tool that processes HTML files exported from SismiCAD (structural engineering software) and joins paired images (JPG views + GIF scale legends) into single PNG files for easy import into LibreOffice Writer documents.

## Package Management

This project uses **uv** for dependency management (not pip):

- Install dependencies: `uv sync`
- Run CLI command: `uv run join_img_html <source_directory>`
- Add dependencies: `uv add <package>` (never edit pyproject.toml directly for dependencies)

## Project Structure

- **src layout**: Code is in `src/join_img_html/` following Python packaging best practices
- **Single module**: `main.py` contains the entire CLI implementation
- **Entry point**: Defined in `pyproject.toml` as `join_img_html.main:join_img_html`

## Core Algorithm

The tool expects a specific HTML+image structure from SismiCAD exports:

1. **HTML parsing**: Extracts image references using regex pattern `(?<=img src=")(\S+)(?=")`
2. **Image pairing**: Pairs JPG files (views) with subsequent GIF files (value scales)
   - GIF list is shifted by 1 position to align with JPG list
   - Only pairs with existing JPG are processed
3. **Caption extraction**: Finds captions in HTML using pattern `(?<="ff13">)(.+)(?=<)` after each image pair
4. **Image joining**: Concatenates images horizontally into RGBA PNG files
5. **Output**: Saves to destination directory with sanitized caption as filename (illegal filename chars replaced with §)

## CLI Usage

```bash
join_img_html SOURCE [OPTIONS]
  -d, --destination TEXT  # Output directory (default: current directory)
  -n, --dir_name TEXT     # Override output folder name (default: HTML filename)
  -k, --keep_files        # Keep original files (default: deletes them)
```

## Important Implementation Notes

- Image pairs follow strict ordering: JPG always precedes GIF
- Caption sanitization replaces `[\\/*?<>:"|]` with § symbol
- Trailing periods removed from captions to prevent double extensions
- Output format is always PNG (hardcoded as `save_ext = 'png'`)
- By default, original HTML and image files are **deleted** after processing (use `-k` to preserve)
