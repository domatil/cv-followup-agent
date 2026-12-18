"""Two extra fictional jobs for the demo desk (from the Terminal sample data).

Job 1 stays the Praterwerk marketing job parsed from seed/job_posting.md.
Requirement ids are stable: the demo people below refer to them.
"""

BACKEND = {
    "title": "Backend Engineer (Python)",
    "company": "Praterwerk GmbH",
    "location": "Vienna",
    "summary": "Build and run the Python services behind Praterwerk's booking and HR tools.",
    "requirements": [
        {"id": "R1", "text": "Python in production", "type": "must", "category": "skill",
         "how_to_verify": "Ask for one production service, its purpose and the candidate's part in it."},
        {"id": "R2", "text": "Designing and maintaining REST APIs", "type": "must", "category": "skill",
         "how_to_verify": "Ask which API they designed or maintained and how it was versioned."},
        {"id": "R3", "text": "SQL and relational databases", "type": "must", "category": "skill",
         "how_to_verify": "Ask for one concrete query or schema change they made."},
        {"id": "R4", "text": "German at level B2 or higher for team meetings", "type": "must", "category": "language",
         "how_to_verify": "Hold one question in German."},
        {"id": "R5", "text": "Experience with LiveKit or WebRTC", "type": "nice", "category": "skill",
         "how_to_verify": "Ask whether and where they used it."},
        {"id": "R6", "text": "Experience with ATS or HR tools", "type": "nice", "category": "experience",
         "how_to_verify": "Ask which tool and what they built or configured."},
    ],
    "logistics": {"start_date": "2027-02", "hours_per_week": 38.5, "employment_type": "full_time",
                  "work_format": "hybrid", "location": "Vienna, office at Praterstern, 2 days on site",
                  "required_languages": [{"language": "de", "level": "B2"}, {"language": "en", "level": "B2"}],
                  "other": []},
}

FRONTEND = {
    "title": "Frontend Engineer (React)",
    "company": "Praterwerk GmbH",
    "location": "Vienna",
    "summary": "Build the accessible web front ends for Praterwerk's internal tools.",
    "requirements": [
        {"id": "R1", "text": "React in production", "type": "must", "category": "skill",
         "how_to_verify": "Ask for one React app they shipped and their part in it."},
        {"id": "R2", "text": "TypeScript", "type": "must", "category": "skill",
         "how_to_verify": "Ask how they typed one data model or API response."},
        {"id": "R3", "text": "Accessible UI (WCAG)", "type": "must", "category": "skill",
         "how_to_verify": "Ask for one accessibility fix they made and how they tested it."},
        {"id": "R4", "text": "German at level B2 or higher", "type": "must", "category": "language",
         "how_to_verify": "Hold one question in German."},
        {"id": "R5", "text": "Design systems", "type": "nice", "category": "experience",
         "how_to_verify": "Ask whether they built or used a component library."},
        {"id": "R6", "text": "Next.js", "type": "nice", "category": "skill",
         "how_to_verify": "Ask where they used it."},
    ],
    "logistics": {"start_date": "2027-03", "hours_per_week": 38.5, "employment_type": "full_time",
                  "work_format": "hybrid", "location": "Vienna, office at Praterstern, 2 days on site",
                  "required_languages": [{"language": "de", "level": "B2"}, {"language": "en", "level": "B2"}],
                  "other": []},
}
