# Known limitations

**Accuracy**
- Accuracy was measured on fake resumes made by one program. Real resumes are messier, so expect lower figures until you have tried your own.
- English only. Resumes in other languages or scripts have not been tested.
- The warning sign cannot catch every mistake. A value that is printed in the resume but belongs somewhere else can look fine. Check important details on the page.
- Scans: the rupee sign is often lost, and spaces or similar letters can change ("Power Bl" for "Power BI").
- Handwriting is not read.
- "Current title" and "Current company" stay empty when no job is marked as still running, even if a title stands under the name.
- Only the first 15 pages of one resume are read.

**Files**
- Old Word files (.doc), .rtf, .odt and password-protected files are skipped with a reason.
- Word files have no fixed pages, so the page shown in the app is a simple redrawing of the text, not Word's own layout.
- Limits: 50 MB for a file, 800 MB for a ZIP, 300 pages for a PDF.

**Speed**
- Without a suitable graphics card a large batch takes hours. See the measurements in the README.
- Only one NVIDIA laptop card with 8 GB was available for testing. AMD, Intel and older cards are untested; the app tests the card at each start and changes to the processor if the answers are wrong or very slow.
- The processor must support AVX2 (most made since 2015).

**Security**
- The installer is not signed, so Windows shows a warning. Signing needs a paid certificate.
- The firewall rule is added only when the app is installed for all users.
- OpenSSL, inside the encryption library, contains network code. Nothing in the app calls it, and no connection was seen in any test.
- Windows itself may keep traces in its page file. Use BitLocker.
- An exported Excel file without a password can be read by anyone who gets it.

**Not tested yet**
- A clean PC without Python (kit and checklist: `packaging/clean_pc`).
- Real resumes.
- A batch of 500 resumes from start to end in the installed app: 274 were processed before the test was stopped on purpose.
