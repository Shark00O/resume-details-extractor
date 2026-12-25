# Accuracy

All resumes here are fake. Real ones are messier, so expect lower figures until you have tried your own.

## Quick mode (no AI, version 1.1)

Measured in the installed app without the AI model, held to four processor cores, on 150 new fake resumes: PDFs, Word files, scans, photos, sidebars and tables. The program was finished before they were made, and nothing was changed afterwards. Every target is met.

| Field | Right, when printed | Resumes with it | Kept empty, when not printed | Target |
|---|---|---|---|---|
| Email | 100.0% | 146 | 100.0% | 98% |
| Phone | 100.0% | 149 | 100.0% | 98% |
| Alternate phone | 100.0% | 21 | 100.0% | 90% |
| LinkedIn | 100.0% | 87 | 100.0% | 90% |
| GitHub / portfolio | 100.0% | 32 | 100.0% | 90% |
| Full name | 100.0% | 150 | - | 97% |
| City | 98.5% | 137 | 100.0% | 90% |
| State | 100.0% | 71 | 100.0% | 90% |
| Total experience | 99.2% | 133 | 100.0% | 90% |
| Current title | 99.0% | 100 | 100.0% | 90% |
| Current company | 100.0% | 100 | 100.0% | 90% |
| Highest qualification | 100.0% | 150 | - | 90% |
| College | 100.0% | 150 | - | 90% |
| Graduation year | 100.0% | 150 | - | 90% |
| Skills | 99.8% | 150 | - | 90% |
| Certifications | 100.0% | 79 | 100.0% | 90% |
| Languages | 100.0% | 95 | 100.0% | 90% |
| Notice period | 100.0% | 58 | 100.0% | 90% |
| Current CTC | 96.2% | 53 | 100.0% | 90% |
| Expected CTC | 100.0% | 45 | 100.0% | 90% |
| All jobs (title, company, dates) | 99.7% | 133 | 100.0% | 90% |
| All education (degree, college, year) | 99.4% | 150 | - | 90% |

- 8 of 3,000 values were wrong or missing, 6 of them in scans (a lost rupee sign, a missing space, two table cells read as one). Only 2 of the 8 carried a warning, so a value without a warning can still be wrong.
- 29 correct values carried a warning.
- The names and companies come from the same lists as the earlier test sets, so these are new resumes but not entirely new words.
- Time: 2 minutes 15 seconds for the whole batch. Memory: 84 MB for the window, 20 MB for the rules, and up to 940 MB for each scan being read.

### Layouts the generator never makes

Those 150 come from one generator, so they look alike. To see how Quick mode copes with other styles, 53 resumes were written by hand: a nurse, a driver, a chef, a lawyer, students, UK and US styles, LinkedIn exports, sidebars, tables inside tables. Sets 2 to 5 were each scored once before anything was changed for them:

| Set | Layouts | Right at the first try |
|---|---|---|
| 2 | 10 | 86% |
| 3 | 8 | 92% |
| 4 | 8 | 86% |
| 5 | 6 | 93% |

About **89% on a layout it has never seen** is the honest figure for unusual resumes. The causes were then fixed, so all 53 are right now, which says nothing about the next new layout. For comparison, the AI gets 93% on the same 53.

## AI mode (version 1.0)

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
