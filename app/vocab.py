"""Shared vocabularies: institutions, companies, skills, sectors, cities.

Used by both the data pipeline (to read founder bios) and the app (to read a CV), so the two sides
speak the same language and a "shared college" or "shared company" match is an exact canonical match.
"""
from __future__ import annotations

import re

# canonical name -> regex alternatives (case-insensitive, word-bounded)
INSTITUTIONS: dict[str, list[str]] = {
    "IIT Bombay": [r"IIT[\s-]*Bombay", r"IIT[\s-]*B\b", r"IITB", r"Indian Institute of Technology,?\s*Bombay"],
    "IIT Delhi": [r"IIT[\s-]*Delhi", r"IITD", r"Indian Institute of Technology,?\s*Delhi"],
    "IIT Madras": [r"IIT[\s-]*Madras", r"IITM\b", r"Indian Institute of Technology,?\s*Madras"],
    "IIT Kanpur": [r"IIT[\s-]*Kanpur", r"IITK", r"Indian Institute of Technology,?\s*Kanpur"],
    "IIT Kharagpur": [r"IIT[\s-]*Kharagpur", r"IIT[\s-]*KGP", r"Indian Institute of Technology,?\s*Kharagpur"],
    "IIT Roorkee": [r"IIT[\s-]*Roorkee", r"Indian Institute of Technology,?\s*Roorkee"],
    "IIT Guwahati": [r"IIT[\s-]*Guwahati", r"Indian Institute of Technology,?\s*Guwahati"],
    "IIT (BHU) Varanasi": [r"IIT[\s-]*\(?BHU\)?", r"Institute of Technology,?\s*Banaras Hindu University", r"IIT[\s-]*Varanasi"],
    "IIT Hyderabad": [r"IIT[\s-]*Hyderabad", r"Indian Institute of Technology,?\s*Hyderabad"],
    "IIT Indore": [r"IIT[\s-]*Indore", r"Indian Institute of Technology,?\s*Indore"],
    "IIT (ISM) Dhanbad": [r"ISM[\s-]*Dhanbad", r"Indian School of Mines", r"IIT[\s-]*\(?ISM\)?"],
    "IISc Bangalore": [r"IISc", r"Indian Institute of Science"],
    "BITS Pilani": [r"BITS[\s-]*Pilani", r"Birla Institute of Technology (?:and|&) Science", r"\bBITS\b"],
    "IIIT Hyderabad": [r"IIIT[\s-]*Hyderabad", r"IIIT[\s-]*H\b", r"International Institute of Information Technology,?\s*Hyderabad"],
    "IIIT Bangalore": [r"IIIT[\s-]*Bangalore", r"IIIT[\s-]*B\b", r"International Institute of Information Technology,?\s*Bangalore"],
    "IIIT Delhi": [r"IIIT[\s-]*Delhi", r"IIIT[\s-]*D\b", r"Indraprastha Institute of Information Technology"],
    "IIIT Allahabad": [r"IIIT[\s-]*Allahabad", r"Indian Institute of Information Technology,?\s*Allahabad"],
    "IIIT Bhopal": [r"IIIT[\s-]*Bhopal", r"Indian Institute of Information Technology,?\s*Bhopal"],
    "NIT Trichy": [r"NIT[\s-]*Trichy", r"NIT[\s-]*Tiruchirappalli", r"National Institute of Technology,?\s*Tiruchirappalli", r"Regional Engineering College,?\s*Tiruchirappalli"],
    "NIT Surathkal": [r"NIT[\s-]*Surathkal", r"NITK", r"National Institute of Technology Karnataka"],
    "NIT Warangal": [r"NIT[\s-]*Warangal", r"National Institute of Technology,?\s*Warangal"],
    "NIT Calicut": [r"NIT[\s-]*Calicut", r"National Institute of Technology,?\s*Calicut"],
    "NIT Kurukshetra": [r"NIT[\s-]*Kurukshetra", r"National Institute of Technology,?\s*Kurukshetra"],
    "MNIT Jaipur": [r"MNIT", r"Malaviya National Institute of Technology"],
    "MNNIT Allahabad": [r"MNNIT", r"Motilal Nehru National Institute of Technology"],
    "Delhi Technological University": [r"Delhi Technological University", r"\bDTU\b", r"Delhi College of Engineering"],
    "NSUT Delhi": [r"Netaji Subhas", r"\bNSIT\b", r"\bNSUT\b"],
    "VIT Vellore": [r"Vellore Institute of Technology", r"\bVIT\b"],
    "Manipal Institute of Technology": [r"Manipal Institute of Technology", r"Manipal University", r"\bMIT Manipal"],
    "Jadavpur University": [r"Jadavpur University"],
    "Anna University": [r"Anna University", r"College of Engineering,?\s*Guindy"],
    "University of Delhi": [r"University of Delhi", r"Delhi University", r"Shri Ram College of Commerce", r"\bSRCC\b", r"St\.? Stephen'?s College"],
    "University of Mumbai": [r"University of Mumbai", r"Mumbai University", r"Wilson College"],
    "IIM Ahmedabad": [r"IIM[\s-]*Ahmedabad", r"IIM[\s-]*A\b", r"Indian Institute of Management,?\s*Ahmedabad"],
    "IIM Bangalore": [r"IIM[\s-]*Bangalore", r"IIM[\s-]*B\b", r"Indian Institute of Management,?\s*Bangalore"],
    "IIM Calcutta": [r"IIM[\s-]*Calcutta", r"IIM[\s-]*C\b", r"Indian Institute of Management,?\s*Calcutta"],
    "IIM Lucknow": [r"IIM[\s-]*Lucknow", r"Indian Institute of Management,?\s*Lucknow"],
    "Indian School of Business": [r"Indian School of Business", r"\bISB\b"],
    "Stanford University": [r"Stanford"],
    "Harvard University": [r"Harvard"],
    "Massachusetts Institute of Technology": [r"Massachusetts Institute of Technology", r"\bMIT\b(?![\s-]*Manipal)"],
    "Carnegie Mellon University": [r"Carnegie Mellon", r"\bCMU\b"],
    "UC Berkeley": [r"UC Berkeley", r"University of California,?\s*Berkeley"],
    "University of Pennsylvania": [r"University of Pennsylvania", r"Wharton"],
    "Columbia University": [r"Columbia University", r"Columbia Business School"],
    "Cornell University": [r"Cornell"],
    "Georgia Tech": [r"Georgia Tech", r"Georgia Institute of Technology"],
    "University of Illinois Urbana-Champaign": [r"Urbana[\s-]*Champaign", r"\bUIUC\b"],
    "University of Michigan": [r"University of Michigan"],
    "Purdue University": [r"Purdue"],
    "ETH Zurich": [r"ETH Z[uü]rich"],
    "MIPT": [r"Moscow Institute of Physics and Technology", r"\bMIPT\b"],
    "London Business School": [r"London Business School"],
    "INSEAD": [r"INSEAD"],
}


def institution_family(canonical: str) -> str | None:
    for fam in ("IIT", "IIIT", "NIT", "IIM", "BITS", "IISc"):
        if canonical.startswith(fam) or canonical.startswith("M" + fam) or canonical.startswith("MN" + fam):
            return {"MNIT": "NIT", "MNNIT": "NIT"}.get(fam, fam)
    if "NIT" in canonical:
        return "NIT"
    return None


# Companies a founder may have worked at before (and a candidate may have interned at).
COMPANIES: dict[str, list[str]] = {
    "Google": [r"Google"], "Microsoft": [r"Microsoft"], "Amazon": [r"Amazon(?!\s*Leo)"], "Meta": [r"Meta Platforms", r"Facebook"],
    "Apple": [r"Apple Inc", r"\bApple\b"], "Uber": [r"\bUber\b"], "Yahoo": [r"Yahoo"], "LinkedIn": [r"LinkedIn"],
    "Twitter": [r"Twitter"], "Salesforce": [r"Salesforce"], "Adobe": [r"Adobe"], "Oracle": [r"Oracle"], "IBM": [r"\bIBM\b"],
    "Cisco": [r"Cisco"], "SAP": [r"\bSAP\b"], "Intel": [r"\bIntel\b"], "Qualcomm": [r"Qualcomm"], "NVIDIA": [r"NVIDIA"],
    "Texas Instruments": [r"Texas Instruments"], "Samsung": [r"Samsung"], "Tesla": [r"Tesla"], "VMware": [r"VMware"],
    "Walmart": [r"Walmart"], "Visa": [r"\bVisa Inc"], "Mastercard": [r"Mastercard"], "American Express": [r"American Express"],
    "Flipkart": [r"Flipkart"], "Myntra": [r"Myntra"], "Ola": [r"\bOla Cabs\b", r"\bANI Technologies"], "Paytm": [r"Paytm"],
    "Swiggy": [r"Swiggy"], "Zomato": [r"Zomato"], "PhonePe": [r"PhonePe"], "Razorpay": [r"Razorpay"], "FreeCharge": [r"FreeCharge"],
    "Freshworks": [r"Freshworks", r"Freshdesk"], "Zoho": [r"Zoho"], "InMobi": [r"InMobi"], "Snapdeal": [r"Snapdeal"],
    "Directi": [r"Directi"], "Media.net": [r"Media\.net"], "Housing.com": [r"Housing\.com"], "Quikr": [r"Quikr"], "OYO": [r"\bOYO\b"],
    "BYJU'S": [r"BYJU'?S"], "Dunzo": [r"Dunzo"], "Practo": [r"Practo"], "Ola Electric": [r"Ola Electric"], "Unacademy": [r"Unacademy"],
    "Infosys": [r"Infosys"], "TCS": [r"Tata Consultancy", r"\bTCS\b"], "Wipro": [r"Wipro"], "Accenture": [r"Accenture"],
    "McKinsey": [r"McKinsey"], "BCG": [r"Boston Consulting", r"\bBCG\b"], "Bain": [r"Bain & Company", r"\bBain\b"],
    "Goldman Sachs": [r"Goldman Sachs"], "Morgan Stanley": [r"Morgan Stanley"], "JPMorgan": [r"J\.?\s*P\.?\s*Morgan"],
    "Deutsche Bank": [r"Deutsche Bank"], "Citi": [r"Citibank", r"Citigroup"], "Deloitte": [r"Deloitte"], "EY": [r"Ernst & Young", r"\bEY\b"],
    "KPMG": [r"KPMG"], "PwC": [r"PwC", r"PricewaterhouseCoopers"], "Hindustan Unilever": [r"Hindustan Unilever", r"Unilever"],
    "Procter & Gamble": [r"Procter & Gamble", r"\bP&G\b"], "Reliance": [r"Reliance Industries", r"Reliance Jio"],
    "ISRO": [r"\bISRO\b", r"Indian Space Research Organisation", r"Vikram Sarabhai Space Centre"], "DRDO": [r"\bDRDO\b"],
    "Sequoia Capital": [r"Sequoia"], "Bain Capital": [r"Bain Capital"], "Tiger Global": [r"Tiger Global"],
    "Aadhaar / UIDAI": [r"UIDAI", r"Aadhaar"], "Microsoft Research": [r"Microsoft Research"], "AI4Bharat": [r"AI4Bharat"],
    "Visage": [r"\bVisage\b"],
}

# skill canonical -> regex
SKILLS: dict[str, str] = {
    "Python": r"Python", "C++": r"C\+\+", "C": r"(?<![\w+#])C(?![\w+#])(?=\s*(?:,|/|\)|\||$| and | programming))", "Java": r"\bJava\b(?!\s*Script)",
    "JavaScript": r"JavaScript|\bJS\b", "TypeScript": r"TypeScript", "Go": r"\bGolang\b|\bGo\b(?=\s*(?:,|/|\)|lang))", "Rust": r"\bRust\b",
    "Kotlin": r"Kotlin", "Swift": r"\bSwift\b", "SQL": r"\bSQL\b", "R": r"(?<![\w])R(?=\s*(?:,|/|\)|$| programming))", "Scala": r"Scala\b",
    "MATLAB": r"MATLAB", "Verilog": r"Verilog", "VHDL": r"VHDL", "SystemVerilog": r"SystemVerilog",
    "React": r"\bReact(?:\.js|JS)?\b(?!\s*Native)", "Next.js": r"Next\.?js", "Node.js": r"Node(?:\.js|JS)", "Express": r"Express(?:\.js)?\b",
    "Django": r"Django", "Flask": r"Flask", "FastAPI": r"FastAPI", "Spring Boot": r"Spring\s*Boot", "GraphQL": r"GraphQL",
    "REST APIs": r"REST(?:ful)?\s*API", "HTML/CSS": r"\bHTML5?\b|\bCSS3?\b", "Tailwind": r"Tailwind",
    "Pandas": r"Pandas", "NumPy": r"NumPy", "Spark": r"\bSpark\b|PySpark", "Kafka": r"Kafka", "Airflow": r"Airflow", "dbt": r"\bdbt\b",
    "Snowflake": r"Snowflake", "BigQuery": r"BigQuery", "Redshift": r"Redshift", "Hadoop": r"Hadoop", "ETL": r"\bETL\b|\bELT\b",
    "Tableau": r"Tableau", "Power BI": r"Power\s*BI", "Excel": r"\bExcel\b", "PostgreSQL": r"Postgre(?:SQL|s)", "MySQL": r"MySQL",
    "MongoDB": r"Mongo(?:DB)?", "Redis": r"Redis", "Elasticsearch": r"Elastic\s*search", "Data Engineering": r"data engineering|data pipelines?",
    "Machine Learning": r"Machine Learning|\bML\b", "Deep Learning": r"Deep Learning", "PyTorch": r"PyTorch", "TensorFlow": r"TensorFlow",
    "Keras": r"Keras", "scikit-learn": r"scikit[\s-]*learn|sklearn", "NLP": r"\bNLP\b|Natural Language", "Computer Vision": r"Computer Vision|\bOpenCV\b",
    "LLMs": r"\bLLMs?\b|Large Language Model|GPT", "RAG": r"\bRAG\b|Retrieval[\s-]Augmented", "LangChain": r"LangChain|LangGraph",
    "Generative AI": r"Generative AI|GenAI|Gen AI", "AI Agents": r"\bagents?\b|agentic", "Hugging Face": r"Hugging\s*Face|Transformers",
    "XGBoost": r"XGBoost|LightGBM", "Statistics": r"Statistics|Statistical",
    "AWS": r"\bAWS\b|Amazon Web Services", "GCP": r"\bGCP\b|Google Cloud", "Azure": r"\bAzure\b", "Docker": r"Docker",
    "Kubernetes": r"Kubernetes|\bK8s\b", "Terraform": r"Terraform", "CI/CD": r"CI/CD|GitHub Actions|Jenkins", "Linux": r"Linux", "Git": r"\bGit\b",
    "Embedded Systems": r"Embedded", "Arduino": r"Arduino", "Raspberry Pi": r"Raspberry\s*Pi", "FPGA": r"FPGA", "VLSI": r"VLSI",
    "PCB Design": r"\bPCB\b", "IoT": r"\bIoT\b|Internet of Things", "Microcontrollers": r"Microcontroller|STM32|ESP32|\bAVR\b",
    "Signal Processing": r"Signal Processing|\bDSP\b", "RTL Design": r"\bRTL\b", "Cadence": r"Cadence",
    "Product Management": r"Product Management|Product Manager|\bPRDs?\b", "A/B Testing": r"A/B test", "Figma": r"Figma",
    "User Research": r"User Research|user interviews", "Product Analytics": r"Mixpanel|Amplitude|product analytics|funnels?",
    "Android": r"Android", "iOS": r"\biOS\b", "Flutter": r"Flutter", "React Native": r"React\s*Native",
    "Competitive Programming": r"Competitive Programming|Codeforces|CodeChef|LeetCode|ICPC",
    "Data Structures & Algorithms": r"Data Structures|Algorithms|\bDSA\b", "Distributed Systems": r"Distributed Systems|microservices",
    "ROS": r"\bROS\s*2?\b","Selenium/Playwright": r"Selenium|Playwright|Puppeteer|web scraping|scraper",
}

# sector -> keywords (lowercase substrings)
SECTORS: dict[str, list[str]] = {
    "Fintech": ["fintech", "payment", "lending", "credit card", "credit", "banking", "neobank", "investing", "investment platform",
                "stock", "trading", "brokerage", "wealth", "mutual fund", "insurance", "upi", "loan", "financial services"],
    "AI": ["artificial intelligence", " ai ", "ai-", "machine learning", "large language model", "llm", "generative", "conversational ai",
           "speech recognition", "computer vision", "deep learning", "foundation model", "chatbot", "agents"],
    "Developer tools": ["developer", "api platform", "apis", "sdk", "software testing", "testing platform", "open-source", "open source",
                        "graphql", "database", "observability", "devops", "low-code"],
    "B2B SaaS": ["saas", "software-as-a-service", "b2b software", "crm", "hr software", "human resource", "marketing automation",
                 "customer engagement", "subscription billing", "enterprise software", "cloud-based"],
    "E-commerce": ["e-commerce", "ecommerce", "quick commerce", "quick-commerce", "marketplace", "online retail", "grocery", "d2c",
                   "direct-to-consumer", "reseller", "online shopping"],
    "Mobility & EV": ["electric vehicle", "electric scooter", "ev ", "electric two-wheeler", "ride-hailing", "bike taxi", "mobility",
                      "automotive", "used car", "used cars", "motorcycle"],
    "Space": ["space", "satellite", "rocket", "launch vehicle", "earth observation", "aerospace", "orbital", "hyperspectral"],
    "Hardware & Deeptech": ["hardware", "semiconductor", "chip", "electronics", "drone", "uav", "battery", "batteries", "wearable",
                            "smart ring", "consumer electronics", "iot", "sensors", "manufacturing technology", "deep tech", "deeptech"],
    "Healthtech": ["health", "healthcare", "medical", "hospital", "fitness", "pharmacy", "diagnostics lab", "pathology", "doctor", "surgery", "radiology"],
    "Edtech": ["education", "edtech", "learning", "test preparation", "test prep", "courses", "students", "upskilling", "exam"],
    "Logistics": ["logistics", "delivery", "shipping", "supply chain", "freight", "courier", "intra-city"],
    "B2B Commerce & Manufacturing": ["b2b", "procurement", "manufacturing", "msme", "industrial", "construction material", "raw material"],
    "Consumer & Social": ["social media", "social network", "content", "gaming", "fantasy sports", "entertainment", "short video",
                          "short-video", "creators", "consumer app", "audio"],
    "Climate & Energy": ["energy", "climate", "sustainab", "solar", "clean", "charging", "battery swapping", "carbon"],
    "Data & Analytics": ["analytics", "data platform", "metadata", "data engineering", "data warehouse", "business intelligence", "data catalog"],
}

# Which candidate skills are relevant to which sector (used only to phrase "your X fits a Y company"; we never claim a startup's stack).
SECTOR_SKILLS: dict[str, set[str]] = {
    "Fintech": {"Java", "Go", "Python", "SQL", "PostgreSQL", "Kafka", "Distributed Systems", "Data Engineering", "Machine Learning",
                "Spring Boot", "Redis", "AWS"},
    "AI": {"Python", "Machine Learning", "Deep Learning", "PyTorch", "TensorFlow", "NLP", "LLMs", "RAG", "LangChain", "Generative AI",
           "AI Agents", "Hugging Face", "Computer Vision", "scikit-learn", "Statistics"},
    "Developer tools": {"TypeScript", "JavaScript", "Go", "Node.js", "React", "GraphQL", "REST APIs", "Docker", "Kubernetes", "CI/CD",
                        "Linux", "Rust", "PostgreSQL", "Distributed Systems"},
    "B2B SaaS": {"React", "Node.js", "TypeScript", "Python", "SQL", "REST APIs", "Product Management", "Product Analytics", "AWS"},
    "E-commerce": {"Data Engineering", "SQL", "Kafka", "Spark", "Machine Learning", "Python", "Java", "Product Analytics", "A/B Testing"},
    "Mobility & EV": {"Embedded Systems", "Microcontrollers", "IoT", "Signal Processing", "PCB Design", "C", "C++", "MATLAB", "Python"},
    "Space": {"Embedded Systems", "C", "C++", "MATLAB", "Signal Processing", "FPGA", "Computer Vision", "Python", "PCB Design"},
    "Hardware & Deeptech": {"Embedded Systems", "VLSI", "FPGA", "Verilog", "RTL Design", "PCB Design", "IoT", "Microcontrollers",
                            "Signal Processing", "C", "C++"},
    "Healthtech": {"Machine Learning", "Computer Vision", "Python", "React", "Data Engineering", "SQL"},
    "Edtech": {"React", "Node.js", "Python", "Product Analytics", "Machine Learning", "SQL", "Android"},
    "Logistics": {"Python", "SQL", "Data Engineering", "Kafka", "Java", "Go", "Machine Learning", "Android"},
    "B2B Commerce & Manufacturing": {"Python", "SQL", "Data Engineering", "React", "Product Management"},
    "Consumer & Social": {"Android", "iOS", "React Native", "Machine Learning", "Kafka", "Spark", "Go", "Product Analytics"},
    "Climate & Energy": {"Embedded Systems", "IoT", "Python", "Data Engineering", "Machine Learning", "Signal Processing"},
    "Data & Analytics": {"Python", "SQL", "Spark", "Airflow", "dbt", "Kafka", "Data Engineering", "Snowflake", "BigQuery", "ETL"},
}

CITIES: dict[str, list[str]] = {
    "Bengaluru": [r"Bengaluru", r"Bangalore"], "Mumbai": [r"Mumbai", r"Bombay(?!\s*(?:Stock|IIT))"], "Delhi NCR": [r"New Delhi",
    r"\bDelhi\b(?!\s*(?:Technological|University|College))", r"Gurgaon", r"Gurugram", r"Noida", r"NCR"],
    "Hyderabad": [r"Hyderabad(?!.*IIIT)"], "Chennai": [r"Chennai", r"Madras(?!\s*IIT)"], "Pune": [r"\bPune\b"], "Kolkata": [r"Kolkata", r"Calcutta"],
    "Ahmedabad": [r"Ahmedabad"], "Jaipur": [r"Jaipur"], "Indore": [r"Indore"], "Bhopal": [r"Bhopal"], "Chandigarh": [r"Chandigarh"],
    "Kochi": [r"Kochi", r"Cochin"], "Remote": [r"\bRemote\b"],
}

ROLE_WORDS = re.compile(
    r"\b(intern|internship|engineer|developer|analyst|manager|associate|scientist|consultant|lead|head|founder|co-founder|"
    r"trainee|researcher|research|assistant|designer|architect|member|volunteer|coordinator|executive|officer|apprentice|fellow)\b",
    re.I,
)


def _compile(d: dict[str, list[str]]) -> list[tuple[str, re.Pattern]]:
    return [(k, re.compile("|".join(f"(?:{p})" for p in v), re.I)) for k, v in d.items()]


_INST = _compile(INSTITUTIONS)
_COMP = _compile(COMPANIES)
_CITY = _compile(CITIES)
_SKILL = [(k, re.compile(v, re.I if k not in {"C", "R", "Go", "Git"} else 0)) for k, v in SKILLS.items()]


def find_institutions(text: str) -> list[str]:
    return [k for k, rx in _INST if rx.search(text or "")]


def find_companies(text: str) -> list[str]:
    return [k for k, rx in _COMP if rx.search(text or "")]


def find_cities(text: str) -> list[str]:
    return [k for k, rx in _CITY if rx.search(text or "")]


def find_skills(text: str) -> list[str]:
    return [k for k, rx in _SKILL if rx.search(text or "")]


def find_sectors(text: str) -> list[str]:
    low = f" {(text or '').lower()} "
    scored = []
    for sector, kws in SECTORS.items():
        hits = sum(1 for kw in kws if kw in low)
        if hits:
            scored.append((hits, sector))
    return [s for _, s in sorted(scored, reverse=True)]
