"""The columns the user can switch, rename and reorder."""
DEFAULT = [
    ("full_name", "Full name"), ("email", "Email"), ("phone", "Phone"), ("alt_phone", "Alternate phone"), ("city", "City"), ("state", "State"),
    ("linkedin", "LinkedIn"), ("portfolio", "GitHub / portfolio"), ("current_title", "Current title"), ("current_company", "Current company"),
    ("experience", "Total experience"), ("skills", "Skills"), ("highest_qualification", "Highest qualification"), ("college", "College"),
    ("graduation_year", "Graduation year"), ("certifications", "Certifications"), ("languages", "Languages"), ("notice_period", "Notice period"),
    ("current_ctc", "Current CTC"), ("expected_ctc", "Expected CTC"), ("source_file", "Source file"), ("pages", "Pages"),
]
KEYS = [k for k, _ in DEFAULT]
NAMES = dict(DEFAULT)
READ_ONLY = {"source_file", "pages"}
JOB_COLS = [("title", "Job title"), ("company", "Company"), ("start", "Start"), ("end", "End")]
EDU_COLS = [("qualification", "Qualification"), ("college", "College"), ("year", "Year")]


def columns(saved: list | None) -> list[dict]:
    """The user's column choices, repaired if the settings file is old or damaged."""
    out, seen = [], set()
    for c in saved or []:
        k = c.get("key") if isinstance(c, dict) else None
        if k in NAMES and k not in seen:
            seen.add(k)
            out.append({"key": k, "name": str(c.get("name") or NAMES[k])[:60], "on": bool(c.get("on", True))})
    return out + [{"key": k, "name": n, "on": True} for k, n in DEFAULT if k not in seen]
