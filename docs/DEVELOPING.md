# For developers

## Folders

| Folder | Contents |
|---|---|
| `src/resume_extractor` | The app |
| `tests` | Automated tests, including 55 malicious and broken files |
| `tools` | Fake resumes, accuracy tests, audit, build and signing scripts |
| `packaging` | PyInstaller and Inno Setup recipes, clean-PC test kit |
| `requirements` | Every package pinned with hashes |
| `release` | Made by the build: installer, model, SBOM and checksums. Not stored here |

## Develop

Needs Windows 10/11 64-bit, Python 3.13 and [uv](https://docs.astral.sh/uv/).

```powershell
uv venv --python 3.13 --seed .venv
uv pip install --require-hashes -r requirements/runtime.txt -r requirements/dev.txt --python .venv\Scripts\python.exe
```

Then prepare three things that are not stored here:

- `models`: the model file from the link above. The app checks its SHA-256.
- `.devpy`: a copy of a Python 3.13 folder. The restricted helpers run from it during development.
- `packaging\cpu`: `llama.dll`, `ggml.dll` and `ggml-base.dll` from the [processor-only build](https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.38/llama_cpp_python-0.3.38-py3-none-win_amd64.whl) of llama-cpp-python 0.3.38 (SHA-256 `8c6a06b7128cd9dff06e9c3d918e6a7a7f95b39554a1bec12e84537df9a4bdf4`)., and `ggml-cpu.dll` from the graphics build of the same version (`.venv\Lib\site-packages\llama_cpp\lib`). The one in the processor-only build was made for AVX-512 and crashes on most PCs; `tools\check_build.py` refuses it.

The installer is made with [Inno Setup](https://jrsoftware.org/isinfo.php) 7, installed to `.inno`.

```powershell
.venv\Scripts\python.exe src\app_main.py                              # run
.venv\Scripts\python.exe -m pytest                                    # tests
.venv\Scripts\python.exe tools\audit.py                               # one audit round
.venv\Scripts\python.exe tools\fake_resumes.py fake_data\new --pool test --count 100 --seed 1
.venv\Scripts\python.exe tools\run_batch.py fake_data\new --errors     # accuracy through the real pipeline
.venv\Scripts\python.exe tools\run_batch.py fake_data\new --device quick   # the same without the AI
.venv\Scripts\python.exe tools\odd_resumes.py fake_data\odd           # 53 hand-written layouts (needs Chrome)
.venv\Scripts\python.exe tools\build.py                               # program, licences, SBOM, installer
.venv\Scripts\python.exe tools\build.py --sign <certificate thumbprint>
```

Only fake resumes belong in this folder. Never add real ones.
