# Publish V2.9 to GitHub — exact steps for HTCONG

Repository to create:

`https://github.com/htcongsgn/quick-pdf-edit-by-htcong`

## 1. Create the repository on GitHub
Use these settings:

- Owner: `htcongsgn`
- Repository name: `quick-pdf-edit-by-htcong`
- Description: `Free and open-source Windows PDF editor and page utility by HTCONG. Edit selectable text, Find & Replace, Merge, Extract and organize PDF pages.`
- Visibility: **Public**
- Add README: **Off**
- Add .gitignore: **No .gitignore**
- Add license: **No license**

Keep the repository empty because this project package already contains README, `.gitignore`, and the full AGPL license. GitHub recommends not initializing an existing project repository with these files to avoid merge conflicts.

## 2. Publish the exact source
### Recommended: Git for Windows
Open Command Prompt / Git Bash in this project folder and run:

```bat
git init -b main
git add .
git commit -m "Release Quick PDF Edit by HTCONG v2.9"
git remote add origin https://github.com/htcongsgn/quick-pdf-edit-by-htcong.git
git push -u origin main
git tag -a v2.9 -m "Quick PDF Edit by HTCONG v2.9"
git push origin v2.9
```

If Git asks you to authenticate, sign in to your GitHub account in the browser/Git Credential Manager.

### Alternative: GitHub Desktop
Clone the empty repository, copy all files from this folder into the cloned folder, commit the changes as `Release Quick PDF Edit by HTCONG v2.9`, push to `main`, then create/push tag `v2.9` using Git or GitHub's Release interface.

## 3. Verify before building
Open:

https://github.com/htcongsgn/quick-pdf-edit-by-htcong

Confirm that GitHub shows at least:

- `main.py`
- `pdf_engine.py`
- `README.md`
- `LICENSE.txt`
- `SOURCE_CODE_URL.txt`
- `requirements.txt`
- `assets/`
- `installer/`
- `legal/`

Also confirm `SOURCE_CODE_URL.txt` contains:

`https://github.com/htcongsgn/quick-pdf-edit-by-htcong`

## 4. Build the NSIS installer
Run:

`BUILD_INSTALLER.bat`

The builder uses PyInstaller ONEDIR + NSIS and packages license/source information with the application.

## 5. Create the GitHub Release
On GitHub:

**Releases → Draft a new release**

Use:
- Tag: `v2.9`
- Release title: `Quick PDF Edit by HTCONG v2.9`

Upload:
- `QuickPDFEdit_by_HTCONG_Setup_v2.9.exe`
- generated SHA-256 text file
- optional `QuickPDFEdit_by_HTCONG_v2.9_SOURCE.zip`

Suggested release notes:

```text
Quick PDF Edit by HTCONG v2.9

Free and open-source Windows PDF utility.
License: GNU AGPL v3.0 only.

Main features:
- Edit selectable PDF text
- Find & Replace
- Merge PDFs
- Extract selected pages
- Page Organizer

Windows 10/11 x64.
Source code for this exact release is available under tag v2.9.
No warranty.
```

## 6. Distribution rule for future releases
Always keep binary and source version aligned:

`Setup v2.9 ↔ source tag v2.9`

`Setup v3.0 ↔ source tag v3.0`

When sharing the installer outside GitHub, also share the public source repository URL.
