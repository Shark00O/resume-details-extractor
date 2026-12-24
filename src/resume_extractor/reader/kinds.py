"""File types the app accepts. Kept apart so the main program never imports the parsers."""
KINDS = {".pdf": "pdf", ".docx": "docx", ".jpg": "jpg", ".jpeg": "jpg", ".png": "png", ".zip": "zip"}
MAX_FILE = 50 << 20
MAX_ZIP = 800 << 20
