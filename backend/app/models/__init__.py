# Domain constants & status enums for FeedbackAI

ROLE_STUDENT = "student"
ROLE_STAFF = "staff"
ROLE_ADMIN = "admin"

VALID_ROLES = (ROLE_STUDENT, ROLE_STAFF, ROLE_ADMIN)

COMPLAINT_STATUSES = (
    "Submitted",
    "Under Review",
    "Assigned",
    "In Progress",
    "Resolved",
    "Rejected",
)

PRIORITIES = ("low", "medium", "high", "critical")
SENTIMENTS = ("positive", "neutral", "negative")

DEFAULT_DEPARTMENTS = [
    ("CSE", "Computer Science & Engineering", "Academic department for CS courses, coding labs, and faculty.", "hod.cse@college.edu"),
    ("INFRA", "Campus Infrastructure", "Buildings, utilities, Wi-Fi, and common campus infrastructure.", "infra@college.edu"),
    ("ACAD", "Classrooms & Academics", "Lecture halls, projectors, seating, and academic scheduling.", "academics@college.edu"),
    ("LABS", "Laboratories & Computing", "Science, engineering, and computer laboratories and equipment.", "labs@college.edu"),
    ("LIB", "Central Library", "Books, digital journals, reading rooms, and library services.", "library@college.edu"),
    ("CANTEEN", "Canteen & Food Services", "Campus dining, food quality, hygiene, and catering.", "canteen@college.edu"),
    ("HOSTEL", "Hostel & Residential", "Student hostels, rooms, water, electricity, and mess facilities.", "hostel@college.edu"),
    ("TRANS", "Transportation", "College buses, routes, schedules, and transit safety.", "transport@college.edu"),
    ("PLACE", "Placements & Training", "Campus placements, career guidance, and soft-skills training.", "placements@college.edu"),
    ("EVENTS", "Student Affairs & Events", "Cultural fests, technical symposiums, clubs, and campus events.", "events@college.edu"),
    ("GENERAL", "General Administration", "General feedback, administrative offices, and miscellaneous issues.", "adminoffice@college.edu"),
]

DEFAULT_CATEGORIES = [
    ("teaching-faculty", "Teaching and Faculty", "Course delivery, faculty support, curriculum, and mentoring.", "CSE"),
    ("college-infrastructure", "College Infrastructure", "Campus buildings, Wi-Fi connectivity, power, and common spaces.", "INFRA"),
    ("classrooms", "Classrooms", "Seating, lighting, ventilation, smart boards, and acoustics.", "ACAD"),
    ("laboratories", "Laboratories", "Lab instruments, software, safety, and lab availability.", "LABS"),
    ("library", "Library", "Book availability, digital access, seating, and study environment.", "LIB"),
    ("canteen-food", "Canteen and Food", "Food quality, hygiene, pricing, variety, and service speed.", "CANTEEN"),
    ("hostel-facilities", "Hostel Facilities", "Hostel rooms, sanitation, maintenance, Wi-Fi, and hostel mess.", "HOSTEL"),
    ("transportation", "Transportation", "Bus punctuality, route coverage, condition, and driver conduct.", "TRANS"),
    ("placements-training", "Placements and Training", "Mock interviews, aptitude training, company drives, and internships.", "PLACE"),
    ("college-events", "College Events", "Tech fests, cultural events, workshops, and club activities.", "EVENTS"),
    ("other-issues", "Other Issues", "Any other campus service, administrative issue, or general suggestion.", "GENERAL"),
]

DOMAIN_PRESETS = {
    "college": {
        "label": "Smart College / University",
        "entity_term": "Student",
        "unit_term": "Department",
    },
    "hospital": {
        "label": "Hospital / Healthcare",
        "entity_term": "Patient",
        "unit_term": "Medical Department",
    },
    "restaurant": {
        "label": "Restaurant / Hospitality",
        "entity_term": "Guest",
        "unit_term": "Branch / Section",
    },
    "business": {
        "label": "Enterprise / SaaS Business",
        "entity_term": "Customer",
        "unit_term": "Team / Division",
    },
}
