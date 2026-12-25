# Security audit

Run one round's tools with `python tools/audit.py`. Before it trusts a scanner, the script makes it catch a planted problem, so "0 findings" cannot mean "did not run".

## Round 1

| Check | Result |
|---|---|
| Automated tests | 181 passed |
| Bandit | 50 files, 0 findings |
| Semgrep (python, security-audit, secrets rules) | 121 files, 0 findings |
| pip-audit | 23 packages, 1 known issue, not reachable (F-12) |
| Secret scan | 0 new; accepted: the model's public checksum and made-up test passwords |
| Malicious and broken files | 55, run against the source version and against the finished program; every one ended as intended |
| Sandbox probe | 11 forbidden actions refused inside the sandbox; the same actions succeed outside it, so the test is meaningful |
| Build check | No networking modules; only OpenSSL inside the encryption library contains connection code, and nothing calls it |

### Findings

| ID | Severity | Finding | How it was shown | Fix | Regression test |
|---|---|---|---|---|---|
| F-01 | High | A valid file could be logged as unreadable when several readers ran at once (1 of 120) | Full pipeline run on 120 fake resumes | Database rows are collected while the lock is held | `test_many_threads_never_lose_a_file` (fails 3 of 3 times with the old code) |
| F-02 | High | Names were taken from email or LinkedIn addresses ("mei-agarwal"), and the scoring hid it | Seen on screen; strict scoring showed 90% instead of 99-100% | Text inside addresses no longer counts as proof; scoring made strict | `test_name_is_not_taken_from_an_address` |
| F-03 | High | Installed under Program Files, the helpers would not have started | Code review | Recognises the permission Windows already gives there | `test_program_files_needs_no_permission_change` |
| F-04 | High | On a PC without a graphics driver the AI engine could not load at all | Checked what each library depends on | Both engines are shipped, with a self-test and automatic fall-back | `test_falls_back_to_the_processor`, `test_graphics_card_trial` |
| F-05 | Medium | A crafted 20,000-letter word made a text rule take 1.6 s, freezing the window | Timed attack on every rule | Words and lines are cut to a safe length before any rule runs | `test_giant_words_cannot_freeze_the_window` |
| F-06 | Medium | ZIP files over 60 MB were refused | Code review | Sent in parts; limit now 800 MB | `test_large_zip_is_read` |
| F-07 | Medium | A hijacked reader could have filled the disk | Code review | Limits on messages and bytes per file | `test_reader_cannot_flood_the_disk` |
| F-08 | Medium | 400 nested tables made the Word reader run until its 60 s limit | Malicious file test | Each table reads only its own rows | `docx_deep_table`, `test_nested_table_is_read_once` |
| F-09 | Low | Text copied from a text box could reach Windows cloud clipboard | Code review | Every copy made in the app is marked local-only | `test_every_copy_is_kept_off_the_cloud` |
| F-10 | Low | Normal lines such as "Operating System: Linux" were treated as hostile | Rule tests | Narrower rule | `test_normal_text_is_not_hostile` |
| F-11 | Low | "Show in folder" started Explorer by name only | Code review | Full path to the Windows folder | - |
| F-12 | Info | CVE-2026-137940 in Pillow (ImageMath with TIFF), no fixed version yet | pip-audit | Not reachable: neither part is used, and both are left out of the build. Update when a fix is released | `tools/check_build.py` |

Two checks were themselves wrong at first and were corrected before their results were used: a stress test that passed while its threads crashed, and a secret scan that skipped its own planted secret.

## Round 2

Tools: 222 tests, Bandit, Semgrep, pip-audit and secret scan as in round 1. In addition the code was read again as an attacker, and the installed app was used through its real window.

| ID | Severity | Finding | How it was shown | Fix | Regression test |
|---|---|---|---|---|---|
| F-13 | High | Hovering over a cell could contact another computer: tooltips showed resume text as HTML and loaded pictures named in it, including `\\server\share` addresses | A test tooltip loaded a picture named in its text | All tooltip text is escaped first | `test_tooltips_never_show_resume_text_as_html` |
| F-14 | High | An email broken across lines as "...co.i" + "n" was saved as "...co" with no warning | Seen in a picture of the installed app | The joined form replaces its own first half; an address that still looks cut is marked | `test_email`, `test_cut_email_is_marked_when_the_rest_is_missing` |
| F-15 | Medium | All helpers shared one container, so a hijacked reader could have read another resume from a neighbour's memory | Code review | A container for each helper; opening a neighbour or the app is refused | `test_helpers_cannot_reach_each_other_or_the_app` |
| F-16 | High | 4 of 480 good scans were marked as damaged | 500-resume run in the installed app | Memory hoarding switched off; also one retry, and the place of an error is logged | `test_large_scan_stays_within_its_memory` |
| F-17 | Medium | A 300-page scan could reach the time limit for the whole file and be lost | Code review | Time is given per page | `test_long_files_get_time_per_page` |
| F-18 | Low | Correct degrees such as "B.Com" were marked, because they looked like web addresses (caused by the fix for F-02) | Reasons counted in a test batch | Narrower rule | `test_degrees_are_not_mistaken_for_addresses` |
| F-19 | Low | After setting a passcode, the older key file could have been recovered from the disk | Code review | Old key files are overwritten before deletion | `test_no_copy_of_the_old_key_file` |
| F-20 | Low | A resume could contain the marks that show the model where the resume ends | Code review | The marks are removed from resume text | `test_resume_cannot_close_its_own_block` |

**F-16 in detail.** It first looked like an effect of a busy PC, and the retry alone did not help: the same four files failed again in the next run. The log then showed the place, and measuring showed the cause: these scans needed 2,250 MB and the safety limit is 2,048 MB, because a setting of the text recogniser hoarded memory. Without it they need about 970 MB. With the fix all 125 scans and photos of the batch are read; with the old setting 3 of the 4 files fail again. Tests: `test_large_scan_stays_within_its_memory`, `test_unexpected_read_error_gets_one_more_chance`.

## Round 3

| ID | Severity | Finding | How it was shown | Fix | Regression test |
|---|---|---|---|---|---|
| F-21 | Low | The AI engine kept about 5 GB of memory after a batch was finished | Code review | It is unloaded when the batch ends | `test_model_is_unloaded_after_a_batch` |
| F-22 | Low | An edit made in the instant a batch finished could be overwritten by the duplicate marking | Code review | The resume is read again under the lock before marking | `test_edit_during_the_finish_is_not_lost` |
| F-23 | Low | An "Undo" note could stay visible on the lock screen (it holds no personal details) | Code review | Hidden when locking | - |

Exports were also opened in real Excel, normal and password-protected: no repair message, phones as text, no formulas or links, a wrong password refused (`tools/check_in_excel.py`).

## Round 4 (version 1.1)

Started by a simple question: does it work on a laptop without a graphics card? Version 1.0.0 did not.

| ID | Severity | Finding | How it was shown | Fix | Regression test |
|---|---|---|---|---|---|
| F-24 | High | **Version 1.0.0 could not work on a PC without a suitable graphics card.** The processor-only AI engine was built for AVX-512, which most laptops do not have, and crashed at its first instruction. The app then said that the model file was missing | The finished program was run with the processor only | The engine part for ordinary processors (AVX2) is shipped; the message is right; the build stops if a newer processor would be needed | `test_engine_needs_no_special_processor`, `test_processor_engine_reads_a_resume`, `test_a_crash_is_not_called_a_missing_file`, `tools/check_build.py` |
| F-25 | High | A resume with two current jobs, one dated "2020" and one "Jan 2020", stopped the whole batch | Random texts thrown at the rules | Dates are compared safely, and no single resume can stop a batch any more | `test_two_current_jobs_with_different_kinds_of_dates`, `test_one_strange_resume_never_stops_the_batch` |
| F-26 | Medium | Some PDFs with two full columns came out with spaces between the letters ("P e b ble") | A hand-written test resume | Spaces guessed by the PDF library count only where there is a real gap | `test_letters_placed_one_by_one_stay_together` |
| F-27 | Low | A hyphen at the end of a line was lost, so a LinkedIn address broken there was wrong | New fake resumes | The printed hyphen is kept | `test_hyphen_at_the_end_of_a_line_is_kept` |
| F-28 | Medium | A text built for the purpose kept the new rules busy for 7 s | 1,049 hostile texts, timed | Rule limited; Quick mode also runs in a sandbox with a time limit, so such a text costs one resume at most. The slowest now takes 1 s | `test_no_text_keeps_the_rules_busy`, `test_a_text_that_never_ends_costs_one_resume` |
| F-29 | Low | In a scanned table, the notice period could be taken from the row above | New fake resumes | The value must look like a notice period | - |

**How F-24 was missed.** The fall-back had a test, but with a stand-in instead of the real engine, and the speed on the processor had been measured with a different build than the one that was shipped. Both are now tested with the real thing.

## Where the audit stands

| Round | Critical | High | Medium | Low | Result |
|---|---|---|---|---|---|
| 1 | 0 | 4 | 4 | 3 | All fixed |
| 2 | 0 | 3 | 2 | 3 | All fixed |
| 3 | 0 | 0 | 0 | 3 | All fixed |
| 4 | 0 | 2 | 2 | 2 | All fixed |

Checked with the finished version 1.1.0:

- **Tests:** 337 passed. Bandit, Semgrep and the secret scan: nothing found. pip-audit: only F-12.
- **Without the AI model:** installed without it, 150 resumes from start to end, held to four processor cores. Every file accounted for, and the Excel file agrees with the app.
- **With the AI model:** the finished program read resumes on the graphics card and on the processor alone.
- **Update:** installing over version 1.0.0 kept the earlier batches.
- **Network:** no connection in 936 checks during that batch.
- **Freezes:** the slowest answer of the window was 0.2 s.
- **Privacy of this repository:** built from an allow-list and searched for the developer's name, folders, hardware, accounts and keys (`tools/make_public.py`). The finished program and the installer were searched in the same way.

Checked with version 1.0.0 and not repeated:

- **Crash:** the app was closed by force after 275 of 500 resumes and carried on with exactly the 225 that were left.
- **Leftovers:** an even sample of 83 fake details was searched for in 714 recent files in the app's, Windows' crash-report, recent-file and temp folders. None was readable. 50 files in use by other programs could not be opened.

Still open:

- Two clean rounds in a row. Round 4 found two serious problems, so the count starts again.
- A real low-end laptop. It was imitated by limiting a faster one to four cores.
- A graphics chip built into the processor: the app should skip it and use Quick mode, but none was available to test.
- A clean PC without Python ([checklist](packaging/clean_pc/CHECKLIST.md)).

## Ideas for later (not built)

- Quick mode first, then the AI only for the doubtful resumes
- Tick boxes for choosing which resumes to export
- Hiding the window from screenshots and Windows Recall (it would also block the user's own screenshots and screen sharing)
