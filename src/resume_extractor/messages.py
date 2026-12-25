"""Plain-language messages for problems: what happened, and what to do next."""

FILE = {
    "not_a_pdf": ("This is not a real PDF file.", "Open it in the program that made it and save it as PDF again."),
    "corrupt": ("The file is damaged and cannot be read.", "Ask for a new copy, or open it and save it again."),
    "locked": ("The file is locked with a password.", "Save a copy without the password and add that."),
    "no_pages": ("The file has no pages.", "Check that it is the right file."),
    "too_many_pages": ("The file has more than 300 pages.", "Split it into smaller PDFs and add those."),
    "unsupported": ("This type of file is not supported.", "Use PDF, DOCX, JPG or PNG. Old .doc files can be saved as .docx in Word."),
    "nested_zip": ("This is a ZIP inside another ZIP.", "Unpack it first, then add the files."),
    "zip_bomb": ("This ZIP unpacks to a suspiciously large size, so it was blocked.", "Unpack it yourself only if you trust it."),
    "zip_too_many": ("The ZIP holds more than 5,000 files.", "Split it into smaller ZIPs."),
    "image_too_large": ("The picture is too large (over 50 megapixels).", "Save a smaller copy."),
    "image_too_small": ("The picture is too small to read.", "Scan or photograph it again at a higher quality."),
    "macros": ("The Word file contains macros, so it was blocked.", "Save it as a normal .docx or as PDF."),
    "unsafe_xml": ("The Word file contains unsafe content, so it was blocked.", "Ask for a PDF copy instead."),
    "too_big": ("The file is too large to read safely.", "Files can be up to 50 MB and ZIPs up to 800 MB. Save a smaller copy, or split the ZIP."),
    "timeout": ("Reading the file took too long, so it was stopped.", "Save it as a simple PDF and try again."),
    "crashed": ("The file made the protected reader stop.", "It may be damaged or harmful. Ask for a new copy."),
    "missing": ("The file could not be opened.", "Check that it still exists and is not open in another program."),
    "empty": ("The file is empty.", "Ask for a new copy."),
    "no_text": ("No readable text was found.", "Check the page picture. A clearer scan may help."),
    "sandbox": ("The protected reader could not be started.", "Restart the app. If it happens again, reinstall it."),
}
ENGINE = {
    "model_missing": ("The AI model is not installed.", "Choose \u201cAutomatic\u201d or \u201cQuick\u201d in Settings, which need no model. To add the model, run the installer again with the model file beside it."),
    "model_changed": ("The AI model file has been changed or is damaged, so it was not used.", "Run the installer again to restore it."),
    "engine_start": ("The AI engine cannot run on this PC.", "Choose \u201cQuick\u201d in Settings, then press Continue. Quick mode needs no AI."),
    "model_load": ("The AI model could not be loaded.", "Restart the app. If it happens again, reinstall it."),
    "model_memory": ("There is not enough free memory for the AI model.", "Close other programs and try again, or choose \u201cQuick\u201d in Settings."),
    "model_run": ("The AI model stopped unexpectedly.", "Your work is saved. Press Continue to carry on."),
    "gpu_wrong": ("The graphics card does not give reliable answers with this AI model.", "Choose \u201cAutomatic\u201d or \u201cQuick\u201d in Settings, then press Continue."),
    "gpu_none": ("There is no graphics card with enough memory for the AI model.", "Choose \u201cAutomatic\u201d or \u201cQuick\u201d in Settings, then press Continue."),
    "gpu_slow": ("The graphics card is too slow for this AI model.", "Choose \u201cAutomatic\u201d or \u201cQuick\u201d in Settings, then press Continue."),
    "engine_stopped": ("The AI engine stopped unexpectedly.", "Your work is saved. Press Continue to carry on."),
    "sandbox": FILE["sandbox"],
    "internal": ("Something went wrong in the app.", "Your work is saved. Press Continue to carry on, or restart the app."),
}
RESUME = {
    "hostile_text": "The resume contains text that tries to give orders to software. That text was ignored.",
    "hidden_text": "The resume contains hidden text that cannot be seen on the page. It was ignored.",
    "model_failed": "This resume could not be read properly. Only contact details were filled in.",
    "section_missed": "The resume has a section for jobs, education or skills that could not be read. Check the empty cells.",
    "no_text": "No readable text was found on these pages.",
    "no_contact": "The name or the contact details are missing.",
    "long_resume": "This resume is very long. Only the first part was read (up to 15 pages).",
    "bad_page": "One of its pages is damaged and could not be read.",
    "possible_duplicate": "This may be the same person as another resume in this batch.",
}


def file_text(code: str) -> str:
    a, b = FILE.get(code, FILE["corrupt"])
    return f"{a} {b}"
