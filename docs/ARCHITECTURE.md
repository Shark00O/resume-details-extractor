# Architecture

## Processes

| Process | Job | Rights |
|---|---|---|
| **Main** | Window, encrypted store, export, batch control | Normal user. Never opens a resume's contents itself; it only copies bytes. |
| **Reader** (one per file, then gone) | PDF, DOCX, image and ZIP parsing, OCR, page pictures | AppContainer with no capabilities + Job Object |
| **Quick** (one per batch, when the AI is not used) | Finds the details with rules instead of the model | AppContainer with no capabilities + Job Object; at most 20 seconds per resume |
| **Engine** (one, long-lived) | Runs the language model through `llama-cpp-python` | AppContainer with no capabilities + Job Object; can read only the program folder and the model |

They talk over private pipes with a length-prefixed format (JSON and raw bytes, never `pickle`). There is no server and no port.

## What happens to a resume

1. **Add.** Files, folders and ZIPs are listed. Each file is hashed and stored encrypted, so work can resume even if the original is moved.
2. **Read.** A reader process returns lines of text with word positions, link targets and page pictures. Pages without usable text go through OCR. Columns are read one after the other; table rows stay together.
3. **Split.** For PDFs, code scores each page as "starts a new resume". The user can correct it on the Split Check screen.
4. **Extract by rules.** Email, phones, LinkedIn, GitHub/portfolio come from code, not from the model.
5. **Extract the rest, in one of two ways.** Both return the same strict JSON shape, so everything after this step is the same.
   - **Quick mode** (`engine/quick.py`): finds the sections by their headings, puts wrapped lines and table rows back together, and picks out jobs, degrees and lists with rules. Where it had to guess, the value gets a warning.
   - **AI mode**: the model fills the JSON with text copied from the resume. Bad output is retried once, then marked for review.

   "Automatic" uses the AI only if the model is installed and there is a separate graphics card with enough memory. In every other case, and if the card fails its test, it uses Quick mode.
6. **Check.** Code finds each value in the resume and stores the exact source text and position. Not found means flagged.
7. **Work out.** Experience (overlaps counted once), highest qualification, current job and duplicates are computed in code.
8. **Review, edit, export.**

## Modules (`src/resume_extractor`)

| Module | Contents |
|---|---|
| `reader/` | `pdf`, `docx`, `images`, `ocr`, `layout`, `archive`, `worker` |
| `engine/` | `quick`, `quick_worker`, `rules`, `places`, `dates`, `doc`, `extract`, `splitter`, `duplicates`, `prompt`, `llm`, `native`, `worker`, `pipeline` |
| `security/` | `sandbox` (AppContainer, Job Object), `ipc`, `vault` (AES-GCM, DPAPI, Argon2id), `netguard`, `hardening` |
| `store/` | Encrypted SQLite store |
| `export/` | Excel writer |
| `ui/` | Theme, widgets and the nine screens |

## Technology choices

| Need | Choice | Licence | Why, and what was rejected |
|---|---|---|---|
| Interface | PySide6 Essentials | LGPL-3 | Shipped as separate DLLs, which LGPL allows |
| PDF | pypdfium2 (PDFium) | BSD / Apache | PyMuPDF rejected: AGPL would restrict distribution |
| DOCX | Own reader on `zipfile` + `defusedxml` | PSF | Smaller attack surface than `lxml` |
| OCR | PP-OCRv6 models on ONNX Runtime | Apache / MIT | The `rapidocr` package rejected: it pulls in `requests` and can download models |
| Model runtime | llama-cpp-python, Vulkan build | MIT | One build for NVIDIA, AMD and Intel GPUs; a processor-only copy ships for PCs without a graphics driver |
| Encryption | `cryptography` (AES-GCM, Argon2id) + Windows DPAPI | Apache / BSD | Established library, nothing home-made |
| Excel | XlsxWriter, `msoffcrypto-tool` for passwords | BSD / MIT | Writes text cells explicitly |
| Installer | PyInstaller + Inno Setup | GPL with exception / Inno licence | Both allow distributing the result |
