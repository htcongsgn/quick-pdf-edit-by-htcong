# Quick PDF Edit by HTCONG — V2.10 Open Source Release

A lightweight Windows desktop utility for editing and organizing PDFs. Text editing requires selectable text.

## Features
- Insert Image with live placement, resize, rotation and undo on text or scanned pages
- Accurate selectable-text editing with live preview
- Single-line and paragraph/multiline editing
- Find & Replace Text
- Merge PDFs
- Extract selected pages such as `1,3,7` or `1-3,5,7-9`
- Page Organizer: reorder, delete, rotate, duplicate, and insert pages

## Independent personal project
Quick PDF Edit by HTCONG is an independent personal project developed and maintained by **HTCONG**. It is not affiliated with, sponsored by, endorsed by, or developed on behalf of the author's employer or any other organization.

Copyright © 2026 HTCONG.

## License
Quick PDF Edit by HTCONG is free and open-source software licensed under the **GNU Affero General Public License v3.0 only (AGPL-3.0-only)**.
See `LICENSE.txt`.

PyMuPDF/MuPDF is used through its AGPL licensing route. PySide6/Qt and other third-party components retain their own licenses. See `legal/THIRD_PARTY_NOTICES.txt`.

## Source code
Public source repository:

https://github.com/htcongsgn/quick-pdf-edit-by-htcong

Each binary release should correspond to a source tag with the same version, for example `v2.10`.

## Insert Image (Ctrl+I)

1. Open a PDF and go to the desired page.
2. Choose **Insert Image** and select a PNG, JPG/JPEG, BMP or WebP file.
3. Click to position it, drag to move, or pull a corner to resize. You can type an exact width in mm. Height follows the aspect ratio.
4. Use the arrow keys for fine adjustments, Shift + arrow for larger steps. Rotate by 90° if needed. Cancel or Esc discards the preview.
5. Click **Insert Image**, repeat for any additional images, then **Save As** with a different filename. Undo and Redo work until you close the document.

The image is embedded as PDF page content. Use Undo before saving if you need to place it differently. Save the edited copy before using file-based tools such as Merge or Extract. Image placement does not perform OCR, create digital signatures, verify signatures or redact underlying text. Keep the original signed PDF.

## Run and test

Use Python 3.12, PySide6 6.11.2, PyMuPDF 1.28.2 and fontTools 4.66.0. On Windows run `run_app.bat`. In an environment with these dependencies, use `python -m unittest discover -s tests -v` for the image and regression tests.

## Build

- This package uses the Windows x64 embedded build. With Python 3.12, pip, and NSIS 3 on PATH run `python tools/build_embedded.py`. The builder checks the hashes of CPython and the four Windows wheels. Files are staged under dist and the installer and SHA-256 go into installer_output.
- For the original Windows PyInstaller ONEDIR workflow, run `BUILD_INSTALLER.bat`. This builds a different binary with the same app code and output filename. Keep the checksum that matches your build.
- Keep the source, tag and binary together for public distribution. See `PUBLISH_TO_GITHUB.md` and `RELEASE_CHECKLIST.md`.

## Disclaimer
This software is provided **“as is”**, without warranty of any kind. The author is not liable for loss, corruption, or unintended modification of PDF files. Keep backups of original documents.

This project is independent and is not affiliated with Adobe or any other PDF software vendor. The app is intended for PDFs containing real/selectable text; image-only scanned PDFs are outside the core text-editing scope.
