# Accuracy

Measured in the installed app on 272 newly made fake resumes that were not used to find or fix mistakes: digital PDFs, Word files, scans, photos, sidebars, tables and a PDF holding 20 resumes. Their names and companies come from the same list as two earlier test sets, so they are new resumes but not entirely new words. Every target is met.

| Field | Right, when printed | Resumes with it | Kept empty, when not printed | Target |
|---|---|---|---|---|
| Email | 100.0% | 264 | 100.0% | 98% |
| Phone | 100.0% | 263 | 100.0% | 98% |
| Alternate phone | 100.0% | 50 | 100.0% | 90% |
| LinkedIn | 99.3% | 147 | 100.0% | 90% |
| GitHub / portfolio | 94.6% | 56 | 100.0% | 90% |
| Full name | 98.9% | 272 | - | 97% |
| City | 100.0% | 242 | 100.0% | 90% |
| State | 100.0% | 114 | 100.0% | 90% |
| Total experience | 99.2% | 251 | 100.0% | 90% |
| Current title | 99.5% | 184 | 100.0% | 90% |
| Current company | 99.5% | 184 | 100.0% | 90% |
| Highest qualification | 99.6% | 272 | - | 90% |
| College | 99.6% | 272 | - | 90% |
| Graduation year | 100.0% | 272 | - | 90% |
| Skills | 98.9% | 272 | - | 90% |
| Certifications | 99.2% | 131 | 100.0% | 90% |
| Languages | 100.0% | 168 | 100.0% | 90% |
| Notice period | 99.1% | 107 | 100.0% | 90% |
| Current CTC | 95.0% | 101 | 100.0% | 90% |
| Expected CTC | 100.0% | 87 | 100.0% | 90% |
| All jobs (title, company, dates) | 99.5% | 251 | 100.0% | 90% |
| All education (degree, college, year) | 98.8% | 272 | - | 90% |

- Scoring is strict: only letter case and repeated spaces are forgiven. A missing space or rupee sign counts as wrong.
- 33 of 5,440 values were wrong or missing, and only 4 of those carried a warning. Most are small: a lost rupee sign or space in a scan, or ".NET Core" split in two. 74 correct values also carried a warning.
- Every value shown was found in the resume, or was marked.
- The batch held 500 resumes. It was stopped on purpose after 274; two of those are not counted here because they finished after the scoring.

These are fake resumes made by one program, so expect lower figures on real ones.
