# Which AI model, and why

Four current models with licences that allow redistribution (all Apache 2.0) were run on the same 60 fake practice resumes with the same program. First-party files only; each download was checked against its published SHA-256.

| Model | File size | Seconds per resume (GPU) | Graphics memory | What went wrong |
|---|---|---|---|---|
| **Qwen3.5-4B Q4_K_M** (chosen) | 3.03 GB | 2.0 | 4.6 GB | Almost nothing: 7 wrong or missing values in 60 resumes |
| Gemma 4 E2B Q4_0 | 3.35 GB | 1.1 | 2.6 GB | Often returned only the highest degree; invented spoken languages when none were printed (the checks flagged them) |
| MiniCPM5-2B Q4_K_M | 1.56 GB | 1.3 | 3.2 GB | Names wrong in 15% of resumes |
| Granite 4.2 3B Q4_K_M | 2.24 GB | 2.1 | 4.9 GB | Degree and college mixed up; expected salary missed in a third |

These first-round figures were scored before later fixes to the program, so they are for comparing models only. Current accuracy is in [ACCURACY.md](ACCURACY.md).

On 100 unseen resumes Gemma reached 89% on education (target 90%), so it was not chosen although it is faster. On the processor alone Gemma needs about 13 s per resume and Qwen about 31 s (on the test laptop); held to four cores, Qwen needs 36 s and 5 GB of memory. That is too heavy for small laptops, so version 1.1 has Quick mode, which needs no model.

Tested on a laptop with a mid-range processor and an NVIDIA graphics card with 8 GB, Windows 11.
