# Quick PDF Edit by HTCONG — V2.9 Open Source Release

A lightweight Windows desktop utility for editing and organizing text-based PDF files.

## Features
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

Each binary release should correspond to a source tag with the same version, for example `v2.9`.

## Build technology
- Python 3.12 recommended
- PySide6 6.11.2
- PyMuPDF 1.28.2
- fontTools 4.66.0
- PyInstaller 6.22.3 (ONEDIR)
- NSIS installer

## Build
1. Publish this exact source to the public GitHub repository.
2. Create/push tag `v2.9`.
3. Run `BUILD_INSTALLER.bat` on Windows.
4. Publish the generated installer together with the exact `v2.9` source tag.

See `PUBLISH_TO_GITHUB.md` and `RELEASE_CHECKLIST.md` before public distribution.

## Disclaimer
This software is provided **“as is”**, without warranty of any kind. The author is not liable for loss, corruption, or unintended modification of PDF files. Keep backups of original documents.

This project is independent and is not affiliated with Adobe or any other PDF software vendor. The app is intended for PDFs containing real/selectable text; image-only scanned PDFs are outside the core text-editing scope.
