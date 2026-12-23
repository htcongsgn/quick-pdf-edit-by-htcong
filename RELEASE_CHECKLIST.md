# V2.10 Public Release Compliance Checklist

Complete every item before sharing the installer publicly.

- [ ] Confirm that you have the right to license the application source under AGPL-3.0-only. If the app was created within employment duties, using employer-owned source, or under an IP-assignment policy, obtain the necessary employer/company approval before naming yourself as copyright holder.
- [ ] Create a PUBLIC source repository.
- [ ] Replace `REPLACE_WITH_PUBLIC_GITHUB_REPOSITORY_URL` in `SOURCE_CODE_URL.txt` with the real public URL.
- [ ] Keep `LICENSE.txt` unchanged (GNU AGPL v3 full text).
- [ ] Keep `legal/THIRD_PARTY_NOTICES.txt` and all collected dependency licenses in the binary installer.
- [ ] Keep dependencies pinned in `requirements.txt` for this release.
- [ ] Commit the exact V2.10 source and create Git tag `v2.10` BEFORE or at the same time as publishing the installer.
- [ ] Make the exact source available at no extra charge wherever the installer is offered, or place a clear source link immediately next to the binary download.
- [ ] Preserve PyMuPDF/MuPDF producer/copyright metadata; do not add code designed to strip required producer notices from generated documents.
- [ ] Keep the app independent of Adobe branding. Do not use Adobe Acrobat/PDF product icons or imply Adobe affiliation.
- [ ] Keep the installer free of an EULA that prohibits copying, modification, redistribution, or reverse engineering in ways inconsistent with AGPL/LGPL rights.
- [ ] Use `python tools/build_embedded.py` or the alternative `BUILD_INSTALLER.bat`. Check the notices in the installer.
- [ ] Run and test the generated installer on a clean Windows account or VM.
- [ ] Upload both the installer and the V2.10 source/tag. Keep them available together.
- [ ] Record SHA-256 of the final installer in the GitHub Release notes.

This checklist is a practical compliance aid, not legal advice.
