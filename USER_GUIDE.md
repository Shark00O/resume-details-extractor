# Resume Details Extractor: user guide

Turns a pile of resumes into one Excel file. Everything happens on your PC. The app has no internet connection.

## Install

1. Put these two files in the same folder: `ResumeDetailsExtractor-1.0.0-Setup.exe` and `Qwen3.5-4B-Q4_K_M.gguf` (the AI model).
2. Double-click the Setup file and follow the steps.
   - **Install for all users** needs an administrator and also adds a firewall rule that blocks the app from the internet.
   - **Install for me only** needs no administrator. The app still has no internet connection; only the extra firewall rule is missing.
3. Windows may say "Windows protected your PC", because the installer is not signed with a paid certificate. To be sure the file is the original, compare its SHA-256 with `SHA256SUMS.txt`: open PowerShell in the folder and type `Get-FileHash *Setup.exe`. If it matches, choose More info, then Run anyway.

## Use it

1. **Start a new batch.** Drop in PDF, Word (.docx), JPG or PNG files, whole folders, or ZIP files.
2. **Read files.** Files that cannot be read are skipped and listed with the reason. They never stop the rest.
3. **Split check.** Shown only if a PDF seems to hold several resumes. If a page is in the wrong resume, select it and press Space.
4. **Processing.** You can pause, stop, or close the app. It carries on where it left off. The PC does not go to sleep while a batch is running, but it must stay switched on.
5. **Results.** Click a value to see where it stands on the page. A warning sign means "please look": the reason is shown on the right.
   - Right? Press **Ctrl+K** or *Mark as checked*.
   - Wrong? Double-click the cell and type. Changes are saved at once, and Ctrl+Z undoes them.
   - **F8** jumps to the next value that needs a look.
6. **Export.** Choose, rename and reorder the columns, then save. An existing file is never overwritten.

An empty cell means the detail is not printed in the resume. The app does not guess.

## The Excel file

| Sheet | Contents |
|---|---|
| Candidates | One row per resume. Doubtful cells are yellow |
| Experience | Every job |
| Education | Every degree, diploma and school |
| Needs Review | Every open question, with the reason |
| Processing Log | Every file, including skipped ones and why |

**A normal Excel file is not encrypted.** Anyone who gets it can read these personal details. Tick *Protect the file with a password* if you send it to someone, and give them the password another way.

## Privacy and your data

- The app's data is encrypted and can only be opened from your own Windows account.
- **Passcode (optional):** Settings > App passcode. The app then asks for it when it opens and after a time without activity. **If you forget the passcode, the data cannot be recovered by anyone.** You could only delete everything and start again.
- If the app locks while a batch is running, the batch carries on behind the lock screen.
- **Auto-delete:** Settings > Your data. Old batches are deleted the next time the app opens.
- **Delete all data** removes every batch and the encryption key. Your original resumes and saved Excel files are never touched.
- Turn on BitLocker in Windows as well. It protects traces that Windows itself may write to the disk.

## Update or remove

- **Update:** run the newer Setup file. Your data is kept. If the AI model has not changed, the model file does not need to be beside it.
- **Remove:** Windows Settings > Apps. You are asked whether to keep or delete your data.

## If something goes wrong

| What you see | What to do |
|---|---|
| "The AI model file was not found" or "has been changed" | Run Setup again with the model file beside it |
| "Not enough free memory" | Close other programs, or choose *Processor only* in Settings |
| Processing is slow | Without a suitable graphics card this is normal. Let a large batch run overnight |
| "Windows could not open the key to your data" | The data belongs to another Windows account or PC, or an administrator reset your Windows password. It cannot be opened; delete it and start again |

## Keyboard shortcuts

Ctrl+N new batch, Ctrl+O choose files, Ctrl+Enter main button, Ctrl+P pause, Ctrl+F search, F2 edit, Ctrl+K mark as checked, F8 next to check, Ctrl+Z / Ctrl+Y undo / redo, Ctrl+E export, Ctrl+L lock, Ctrl+1 to Ctrl+8 screens, F1 help.
