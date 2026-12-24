"""Invented people for fake resumes. Everything here is made up; no real person's data is used.

Two separate pools ("dev" and "test") share no names, companies or colleges, so accuracy measured on
the test set cannot come from tuning on the same words.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

AS_OF = (2026, 12)  # the month that "Present" means in every accuracy test

FIRST = {
    "dev": "Aarav Priya Rohan Sneha Vikram Ananya Karthik Meera Imran Fatima Daniel Emily Harpreet Joseph Lakshmi "
           "Nikhil Pooja Suresh Tanvi Wei Olivia Marcus Zoya Gaurav Ishita Manoj Rekha Sameer Teresa Yusuf".split(),
    "test": "Aditya Kavya Siddharth Nandini Farhan Ritu Arjun Deepika Mohammed Sofia Benjamin Charlotte Gurpreet "
            "Thomas Padmavathi Rahul Shreya Venkatesh Divya Mei Hannah Tyrone Noor Abhishek Radhika Sunil Usha "
            "Parth Beatriz Omar O'Connor-Lee".split(),
}
LAST = {
    "dev": "Sharma Iyer Mehta Reddy Khan Nair Gupta Das Singh Fernandes Patel Joshi Kulkarni Chen Walker Brown "
           "Banerjee Pillai Chauhan Bose Rao Mishra Thomas Kazi Verma".split(),
    "test": "Agarwal Menon Kapoor Naidu Siddiqui Krishnan Saxena Ghosh Gill D'Souza Shah Deshpande Hegde Zhang "
            "Hughes Johnson Mukherjee Subramanian Rathore Dutta Murthy Tiwari Mathew Ansari Bhatt".split(),
}
COMPANY = {
    "dev": ["Bluepeak Technologies Pvt Ltd", "Nimbus Data Systems", "Orchid Retail Limited", "Harbour & Finch LLP",
            "Vertex Infra Projects", "Suncrest Hospitals", "Quantora Labs", "Greenfield Foods India", "Mosaic Media House",
            "Pinnacle Finserv", "Redwood Logistics", "Lumen Learning Academy", "Tessera Software Solutions",
            "Copperline Motors", "Asterix Analytics", "Kitewing Travels", "Northgate Bank", "Silverbrook Textiles"],
    "test": ["Cloudharvest Solutions Pvt. Ltd.", "Marigold Consulting", "Ironbridge Engineering Co.", "Zenith Care Clinics",
             "Papertrail Technologies", "Saffron Hospitality Group", "Bright Oak Schools", "Delta Nine Digital",
             "Riverstone Capital Advisors", "Kaleido Design Studio", "Trident Auto Components", "Halcyon Insurance",
             "Fernhill Pharma Limited", "Octave Commerce", "Granite Peak Energy", "Skylark Telecom", "Maple & Rowe",
             "Vantage Point Research"],
}
COLLEGE = {
    "dev": ["Sahyadri Institute of Technology", "Ganga Valley University", "St. Mark's College, Pune", "Deccan School of Business",
            "Nilgiri Engineering College", "Lakeview University", "Kaveri Institute of Management", "Ashoka Pillar College of Commerce",
            "Westmoor University", "Vindhya Polytechnic"],
    "test": ["Aravalli Institute of Engineering", "Coromandel University", "Loyola Hill College", "Malabar School of Management",
             "Narmada College of Science", "Eastbrook University", "Himgiri Technical University", "Sutlej Institute of Commerce",
             "Konkan Polytechnic", "Ridgeway College London"],
}
SCHOOL = ["Kendriya Bal Vidyalaya", "Holy Cross High School", "Sunrise Public School", "Modern English School"]
CITY = [("Pune", "Maharashtra"), ("Bengaluru", "Karnataka"), ("Hyderabad", "Telangana"), ("Chennai", "Tamil Nadu"),
        ("Mumbai", "Maharashtra"), ("Kochi", "Kerala"), ("Jaipur", "Rajasthan"), ("Indore", "Madhya Pradesh"),
        ("Kolkata", "West Bengal"), ("Lucknow", "Uttar Pradesh"), ("Ahmedabad", "Gujarat"), ("Chandigarh", None),
        ("Noida", "Uttar Pradesh"), ("Coimbatore", "Tamil Nadu"), ("Nagpur", "Maharashtra")]
CITY_ABROAD = [("Austin", "Texas"), ("Leeds", None), ("Toronto", "Ontario"), ("Columbus", "OH"), ("Manchester", None)]

ROLES = {
    "software": (["Senior Software Engineer", "Software Engineer", "Associate Software Engineer", "Tech Lead", "Full Stack Developer",
                  "Backend Developer", "QA Engineer", "DevOps Engineer"],
                 ["Python", "Java", "Spring Boot", "React", "Node.js", "C++", "SQL", "PostgreSQL", "Docker", "Kubernetes", "AWS",
                  "Git", "REST APIs", "Jenkins", "TypeScript", "MongoDB", "C#", ".NET Core", "Linux", "Redis"]),
    "data": (["Data Analyst", "Senior Data Analyst", "Data Scientist", "Business Analyst", "BI Developer"],
             ["Python", "R", "SQL", "Power BI", "Tableau", "Excel", "Machine Learning", "Pandas", "Statistics", "Snowflake",
              "Data Modelling", "A/B Testing", "Spark", "Looker"]),
    "finance": (["Accounts Executive", "Senior Accountant", "Finance Manager", "Financial Analyst", "Audit Associate"],
                ["Tally ERP 9", "GST Filing", "MS Excel", "SAP FICO", "Accounts Payable", "Bank Reconciliation", "Budgeting",
                 "Financial Reporting", "TDS", "Variance Analysis", "QuickBooks"]),
    "sales": (["Area Sales Manager", "Sales Executive", "Business Development Manager", "Key Account Manager"],
              ["Lead Generation", "Salesforce CRM", "Negotiation", "Channel Sales", "Cold Calling", "Key Account Management",
               "Market Research", "Team Leadership", "B2B Sales", "Forecasting"]),
    "hr": (["HR Executive", "Talent Acquisition Specialist", "HR Manager", "HR Business Partner"],
           ["Recruitment", "Onboarding", "Payroll", "Employee Engagement", "HRIS", "Performance Management", "Labour Law",
            "Boolean Search", "Grievance Handling"]),
    "nurse": (["Staff Nurse", "Senior Staff Nurse", "ICU Nurse", "Nursing Supervisor"],
              ["Patient Care", "IV Therapy", "Ventilator Management", "Wound Dressing", "Medication Administration", "BLS",
               "Infection Control", "Patient Assessment"]),
    "teacher": (["Mathematics Teacher", "Primary Teacher", "Academic Coordinator", "Science Teacher"],
                ["Lesson Planning", "Classroom Management", "Curriculum Design", "Student Assessment", "Google Classroom",
                 "Parent Communication", "Remedial Teaching"]),
    "civil": (["Site Engineer", "Project Engineer", "Assistant Project Manager", "Quantity Surveyor"],
              ["AutoCAD", "STAAD Pro", "Primavera P6", "Quantity Estimation", "Site Supervision", "Revit", "MS Project",
               "Quality Control", "Billing"]),
    "design": (["Graphic Designer", "Senior Graphic Designer", "UI/UX Designer", "Art Director"],
               ["Adobe Photoshop", "Illustrator", "Figma", "InDesign", "Typography", "Brand Identity", "Wireframing",
                "Motion Graphics", "User Research"]),
    "support": (["Customer Support Executive", "Team Leader - Customer Service", "Process Associate", "Operations Manager"],
                ["Zendesk", "Call Handling", "Escalation Management", "SLA Monitoring", "MS Office", "Email Support",
                 "Quality Audits", "Typing 45 WPM"]),
}
DEGREES = {
    "software": ["B.E. in Computer Science", "B.Tech (Information Technology)", "MCA", "M.Tech in Computer Science", "Bachelor of Technology in Electronics"],
    "data": ["B.Sc. Statistics", "M.Sc. in Data Science", "B.Tech in Computer Engineering", "MBA (Business Analytics)"],
    "finance": ["B.Com", "M.Com", "MBA in Finance", "Bachelor of Commerce"],
    "sales": ["BBA", "MBA in Marketing", "B.Com", "PGDM - Sales & Marketing"],
    "hr": ["MBA in Human Resources", "BBA", "Master of Social Work", "B.A. Psychology"],
    "nurse": ["B.Sc. Nursing", "GNM Diploma", "M.Sc. Nursing"],
    "teacher": ["B.Ed", "M.Sc. Mathematics", "B.Sc. Physics", "M.A. English"],
    "civil": ["B.E. Civil Engineering", "Diploma in Civil Engineering", "M.Tech in Structural Engineering"],
    "design": ["Bachelor of Fine Arts", "Diploma in Graphic Design", "B.Des in Communication Design"],
    "support": ["B.A. English", "B.Com", "BCA"],
}
CERTS = {
    "software": ["AWS Certified Solutions Architect - Associate", "Oracle Certified Java Programmer", "Certified Kubernetes Administrator", "Certified ScrumMaster"],
    "data": ["Google Data Analytics Certificate", "Microsoft Certified: Power BI Data Analyst", "Tableau Desktop Specialist"],
    "finance": ["CMA Inter", "Certificate in GST Practice", "NISM Series VIII"],
    "sales": ["HubSpot Inbound Sales", "Certified Sales Professional"],
    "hr": ["SHRM-CP", "Certified Payroll Professional"],
    "nurse": ["Basic Life Support (BLS)", "Advanced Cardiac Life Support"],
    "teacher": ["CTET Paper II", "Google Certified Educator Level 1"],
    "civil": ["Primavera P6 Professional", "Lean Six Sigma Green Belt"],
    "design": ["Google UX Design Certificate", "Adobe Certified Professional"],
    "support": ["ITIL Foundation", "Six Sigma Yellow Belt"],
}
SPOKEN = ["English", "Hindi", "Marathi", "Tamil", "Telugu", "Kannada", "Malayalam", "Gujarati", "Bengali", "Punjabi", "Urdu", "French", "German"]
BULLETS = [
    "Reduced processing time by {n}% through better planning and automation.", "Worked with a team of {m} to deliver projects on schedule.",
    "Prepared weekly reports for senior management.", "Trained {m} new joiners on internal processes.",
    "Handled a portfolio worth INR {n} lakhs.", "Led migration to a new system with zero downtime.",
    "Coordinated with vendors and clients to resolve open issues.", "Improved customer satisfaction score from 3.{m} to 4.{m}.",
    "Documented procedures and maintained audit records.", "Received the Star Performer award in {y}.",
]
MONTHS = "January February March April May June July August September October November December".split()


@dataclass
class Job:
    title: str
    company: str
    start: tuple[int, int | None]
    end: tuple[int, int | None] | None  # None = still working there
    bullets: list[str] = field(default_factory=list)
    location: str = ""


@dataclass
class Edu:
    degree: str
    college: str
    year: int
    score: str = ""
    start: int | None = None


@dataclass
class Person:
    uid: str
    field_: str
    name: str
    email: str | None
    phone: str | None
    alt_phone: str | None
    city: str | None
    state: str | None
    linkedin: str | None
    portfolio: str | None
    jobs: list[Job]
    education: list[Edu]
    skills: list[str]
    certs: list[str]
    languages: list[str]
    notice: str | None
    ctc: str | None
    ectc: str | None
    headline: str
    summary: str
    date_style: int
    present_word: str
    upper_name: bool


def fmt_date(d: tuple[int, int | None], style: int) -> str:
    y, m = d
    if m is None or style == 6:
        return str(y)
    return [f"{MONTHS[m - 1][:3]} {y}", f"{m:02d}/{y}", f"{MONTHS[m - 1]} {y}", f"{y}-{m:02d}",
            f"{MONTHS[m - 1][:3]}'{y % 100:02d}", f"{MONTHS[m - 1][:3]}. {y}"][style]


def job_dates(j: Job, p: Person) -> str:
    end = p.present_word if j.end is None else fmt_date(j.end, p.date_style)
    sep = [" - ", " \u2013 ", " to ", " \u2013 "][p.date_style % 4]
    return fmt_date(j.start, p.date_style) + sep + end


def job_months(jobs: list[Job], style: int) -> set[int]:
    out: set[int] = set()
    for j in jobs:
        ys, ms = j.start
        ye, me = j.end or AS_OF
        if style == 6:
            a, b = ys * 12, (ye * 12 - 1 if j.end else AS_OF[0] * 12 + AS_OF[1] - 1)
        else:
            a, b = ys * 12 + ms - 1, ye * 12 + me - 1
        out |= set(range(a, b + 1))
    return out


def make_person(uid: str, rng: random.Random, pool: str) -> Person:
    kind = rng.choice(list(ROLES))
    titles, skills = ROLES[kind]
    first, last = rng.choice(FIRST[pool]), rng.choice(LAST[pool])
    mid = rng.choice(["", "", "", " " + rng.choice("ABKMPRSV") + ".", " " + rng.choice(["Kumar", "Devi", "Raj"])])
    name = f"{first}{mid} {last}"
    abroad = rng.random() < 0.15
    slug_f, slug_l = (x.lower().replace("'", "").replace("-", "") for x in (first, last))
    num = rng.randint(1, 99)
    email = rng.choice([f"{slug_f}.{slug_l}{num}@example.com", f"{slug_f}{slug_l}@example.org", f"{slug_l}_{slug_f}{num}@mail.example.net",
                        f"{slug_f[0]}{slug_l}.work@example.co.in"])

    def phone() -> str:
        if abroad:
            return rng.choice([f"+44 7700 900{rng.randint(100, 999)}", f"+1 (512) 555-01{rng.randint(10, 99)}"])
        d = str(rng.choice([98, 97, 99, 88, 70, 81, 90])) + "".join(str(rng.randint(0, 9)) for _ in range(8))
        return rng.choice([f"+91 {d[:5]} {d[5:]}", f"+91-{d}", d, f"{d[:5]}-{d[5:]}", f"0{d}", f"(+91) {d}", f"+91 {d[:3]} {d[3:6]} {d[6:]}"])

    city, state = rng.choice(CITY_ABROAD if abroad else CITY)
    show_state = rng.random() < 0.55
    n_jobs = rng.choices([0, 1, 2, 3, 4], [10, 18, 32, 28, 12])[0]
    companies = rng.sample(COMPANY[pool], max(n_jobs, 1))
    style = rng.choices(range(7), [26, 14, 18, 8, 10, 12, 12])[0]
    jobs: list[Job] = []
    cur_y, cur_m = AS_OF
    ongoing = rng.random() < 0.72
    if not ongoing:
        cur_m -= rng.randint(2, 11)
        if cur_m < 1:
            cur_y, cur_m = cur_y - 1, cur_m + 12
    pick = rng.sample(titles, min(len(titles), max(n_jobs, 1)))
    while len(pick) < n_jobs:
        pick.append(rng.choice(titles))
    for i in range(n_jobs):
        length = rng.randint(8, 52)
        end_abs = cur_y * 12 + cur_m - 1
        start_abs = end_abs - length
        end = None if (i == 0 and ongoing) else (end_abs // 12, end_abs % 12 + 1)
        start = (start_abs // 12, start_abs % 12 + 1)
        if style == 6 and end and end[0] == start[0]:
            start = (start[0] - 1, start[1])
        b = [x.format(n=rng.randint(10, 60), m=rng.randint(2, 9), y=rng.randint(2018, 2025)) for x in rng.sample(BULLETS, rng.randint(1, 4))]
        jobs.append(Job(pick[i], companies[i], start, end, b, rng.choice([city, "", rng.choice(CITY)[0]])))
        gap = rng.choice([1, 1, 1, 2, 5, -4])  # -4 makes two jobs overlap
        prev = start[0] * 12 + start[1] - 1 - gap
        cur_y, cur_m = prev // 12, prev % 12 + 1
    first_year = min((j.start[0] for j in jobs), default=AS_OF[0])
    grad = first_year if jobs else rng.choice([2025, 2026])
    degrees = rng.sample(DEGREES[kind], rng.choice([1, 1, 2]))
    degrees.sort(key=lambda d: 0 if d.startswith(("M.", "MBA", "MCA", "Master", "PGDM")) else 1)
    if len(degrees) == 2 and (degrees[1].startswith(("M.", "MBA", "MCA", "Master", "PGDM")) or not degrees[0].startswith(("M", "PG"))):
        degrees = degrees[:1]
    colleges = rng.sample(COLLEGE[pool], len(degrees))
    edu = []
    for i, (d, c) in enumerate(zip(degrees, colleges)):
        y = grad - 3 * i
        edu.append(Edu(d, c, y, rng.choice(["", f"{rng.randint(60, 89)}%", f"CGPA {rng.randint(65, 95) / 10}"]), y - rng.choice([2, 3, 4]) if rng.random() < 0.4 else None))
    if rng.random() < 0.4:
        base = edu[-1].year - 4
        edu.append(Edu("12th / HSC", rng.choice(SCHOOL), base, f"{rng.randint(60, 95)}%"))
        if rng.random() < 0.6:
            edu.append(Edu("10th / SSC", rng.choice(SCHOOL), base - 2, f"{rng.randint(60, 95)}%"))
    has_ctc = not abroad and rng.random() < 0.45
    lpa = rng.randint(3, 28) + rng.choice([0, 0.5])
    ctc = rng.choice([f"{lpa} LPA", f"INR {lpa} Lakhs per annum", f"\u20b9{int(lpa * 100000):,}"]) if has_ctc and jobs else None
    ectc = rng.choice([f"{lpa + 3} LPA", "Negotiable", f"{lpa + 2}-{lpa + 5} LPA"]) if has_ctc and rng.random() < 0.8 else None
    headline = jobs[0].title if jobs and rng.random() < 0.6 else ""
    return Person(
        uid=uid, field_=kind, name=name, email=email if rng.random() < 0.96 else None, phone=phone() if rng.random() < 0.97 else None,
        alt_phone=phone() if rng.random() < 0.18 else None, city=city if rng.random() < 0.9 else None, state=state if show_state else None,
        linkedin=f"linkedin.com/in/{slug_f}-{slug_l}-{num}" if rng.random() < 0.55 else None,
        portfolio=(f"github.com/{slug_f}{slug_l}{num}" if kind in ("software", "data") else f"www.{slug_f}{slug_l}.example.com") if rng.random() < (0.6 if kind in ("software", "data", "design") else 0.05) else None,
        jobs=jobs, education=edu, skills=rng.sample(skills, rng.randint(5, min(12, len(skills)))),
        certs=rng.sample(CERTS[kind], rng.randint(1, 2)) if rng.random() < 0.5 else [],
        languages=rng.sample(SPOKEN[:2], rng.randint(1, 2)) + rng.sample(SPOKEN[2:], rng.randint(0, 2)) if rng.random() < 0.6 else [],
        notice=rng.choice(["30 days", "Immediate", "2 months", "15 Days", "90 days", "Immediate joiner"]) if rng.random() < 0.4 else None,
        ctc=ctc, ectc=ectc, headline=headline,
        summary=rng.choice(["Motivated professional who enjoys solving practical problems and working with people.",
                            "Results-driven individual looking for a challenging position in a growing organisation.",
                            "Dependable team player with strong communication and planning skills.", ""]),
        date_style=style, present_word=rng.choice(["Present", "Present", "Till Date", "Current", "till now", "Ongoing"]), upper_name=rng.random() < 0.35)


RANK = [("ph.d", 6), ("doctor", 6), ("m.", 5), ("mba", 5), ("mca", 5), ("master", 5), ("pgdm", 5), ("b.", 4), ("bachelor", 4), ("bba", 4), ("bca", 4),
        ("gnm", 3), ("diploma", 3), ("12th", 2), ("10th", 1)]


def degree_rank(d: str) -> int:
    low = d.lower()
    return next((r for k, r in RANK if low.startswith(k)), 0)


def truth(p: Person) -> dict:
    top = max(p.education, key=lambda e: (degree_rank(e.degree), e.year))
    current = next((j for j in p.jobs if j.end is None), None)
    months = len(job_months(p.jobs, p.date_style))
    return {
        "full_name": p.name, "email": p.email, "phone": p.phone or p.alt_phone, "alt_phone": p.alt_phone if p.phone else None,
        "city": p.city, "state": p.state if p.city else None, "linkedin": p.linkedin, "portfolio": p.portfolio,
        "current_title": current.title if current else None, "current_company": current.company if current else None,
        "experience_months": months or None, "skills": p.skills, "highest_qualification": top.degree, "college": top.college,
        "graduation_year": str(top.year), "certifications": p.certs, "languages": p.languages, "notice_period": p.notice,
        "current_ctc": p.ctc, "expected_ctc": p.ectc,
        "jobs": [{"title": j.title, "company": j.company, "start": fmt_date(j.start, p.date_style),
                  "end": p.present_word if j.end is None else fmt_date(j.end, p.date_style)} for j in p.jobs],
        "education": [{"qualification": e.degree, "college": e.college, "year": str(e.year)} for e in p.education],
    }
