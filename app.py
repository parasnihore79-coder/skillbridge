import ast
import json
import multiprocessing
import os
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import pypdf
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

load_dotenv()

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

app = Flask(__name__)
CORS(app)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

CACHE_TTL_SECONDS = 6 * 60 * 60  # Har 6 ghante mein auto-refresh
INTERNSHIP_CACHE: Dict[str, Any] = {"timestamp": 0, "data": None}
SCHOLARSHIP_CACHE: Dict[str, Any] = {"timestamp": 0, "data": None}


def get_gemini_client():
    if GENAI_AVAILABLE and GEMINI_API_KEY:
        try:
            return genai.Client(api_key=GEMINI_API_KEY)
        except Exception as e:
            print(f">>> GEMINI CLIENT INIT ERROR: {e}")
            return None
    return None


def call_gemini_json(prompt: str, use_search: bool = False) -> Optional[Any]:
    """Helper to call google-genai and safely parse JSON responses."""
    client = get_gemini_client()
    if not client:
        print(">>> GEMINI JSON SKIPPED: Client unavailable (check google-genai & GEMINI_API_KEY).")
        return None
    try:
        config_kwargs: Dict[str, Any] = {"temperature": 0.4}
        if use_search:
            config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
        config = types.GenerateContentConfig(**config_kwargs)

        full_prompt = (
            f"{prompt}\n\nIMPORTANT: Return ONLY valid raw JSON without markdown fences or extra text."
        )
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=full_prompt,
            config=config,
        )
        raw = (response.text or "").strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            first_brace = raw.find("{")
            first_bracket = raw.find("[")
            if first_bracket != -1 and (first_brace == -1 or first_bracket < first_brace):
                match = re.search(r"(\[.*\])", raw, flags=re.DOTALL)
            else:
                match = re.search(r"(\{.*\})", raw, flags=re.DOTALL)
            if match:
                return json.loads(match.group(1))
            raise
    except Exception as e:
        print(f">>> GEMINI JSON ERROR: {e}")
        return None


def call_gemini_text(prompt: str, system_instruction: str = "") -> Optional[str]:
    """Helper to call google-genai for single-turn text output."""
    client = get_gemini_client()
    if not client:
        print(">>> GEMINI TEXT SKIPPED: Client unavailable (check google-genai & GEMINI_API_KEY).")
        return None
    try:
        config_kwargs: Dict[str, Any] = {"temperature": 0.6}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        config = types.GenerateContentConfig(**config_kwargs)

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=config,
        )
        return (response.text or "").strip()
    except Exception as e:
        print(f">>> GEMINI TEXT ERROR: {e}")
        return None


def call_gemini_chat(messages: List[Dict[str, str]], system_instruction: str = "") -> str:
    """Multi-turn Gemini chat helper (ChatGPT / Gemini style)."""
    if not GENAI_AVAILABLE:
        return "ERROR: 'google-genai' package installed nahi hai. Terminal mein 'pip install -U google-genai' chalayein."
    if not GEMINI_API_KEY:
        return "ERROR: .env file mein GEMINI_API_KEY nahi mili."

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        contents = []
        for m in messages:
            role = "user" if m["role"] == "user" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=m["text"])],
                )
            )

        config_kwargs: Dict[str, Any] = {"temperature": 0.7}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        config = types.GenerateContentConfig(**config_kwargs)

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=config,
        )
        text = (response.text or "").strip()
        if not text:
            return "API Error: Gemini ne empty response bheja. Kripya apna sawal dobara puchein."
        return text
    except Exception as e:
        print(f">>> GEMINI CHAT ERROR: {e}")
        return f"API Error aaya hai: {str(e)}"


# ==============================================================================
# IN-MEMORY STUDENT STATE & SKILL TAXONOMY
# ==============================================================================

STUDENT_PROFILE: Dict[str, Any] = {
    "name": "Aarav Sharma",
    "email": "aarav.sharma@example.com",
    "phone": "+91 98765 43210",
    "location": "Indore, MP, India",
    "linkedin": "linkedin.com/in/aaravsharma",
    "github": "github.com/aaravsharma-dev",
    "target_role": "Full Stack Developer",
    "verified_coding": False,
    "coding_score": 0,
    "solved_problems": [],
    "skills": ["Python", "HTML", "CSS", "JavaScript", "Git"],
    "missing_skills": ["React.js", "REST APIs", "SQL", "Docker"],
    "resume_summary": "B.Tech Computer Science student passionate about building scalable web applications and solving real-world engineering problems.",
    "ats_score": 68,
}

SKILL_ALIASES = {
    "python": "Python",
    "py": "Python",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "typescript": "TypeScript",
    "ts": "TypeScript",
    "react": "React.js",
    "reactjs": "React.js",
    "react.js": "React.js",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "express": "Express.js",
    "expressjs": "Express.js",
    "flask": "Flask",
    "django": "Django",
    "fastapi": "FastAPI",
    "html": "HTML",
    "html5": "HTML",
    "css": "CSS",
    "css3": "CSS",
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "sql": "SQL",
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "git": "Git",
    "github": "GitHub",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "aws": "AWS",
    "azure": "Microsoft Azure",
    "gcp": "Google Cloud",
    "linux": "Linux",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "restful": "REST APIs",
    "graphql": "GraphQL",
    "c++": "C++",
    "cpp": "C++",
    "java": "Java",
    "c#": "C#",
    "data structures": "Data Structures",
    "dsa": "Data Structures",
    "algorithms": "Algorithms",
    "machine learning": "Machine Learning",
    "ml": "Machine Learning",
    "deep learning": "Deep Learning",
    "dl": "Deep Learning",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "scikit-learn": "Scikit-Learn",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "excel": "Excel",
    "powerbi": "Power BI",
    "power bi": "Power BI",
    "tableau": "Tableau",
    "statistics": "Statistics",
    "nlp": "NLP",
    "llm": "GenAI / LLMs",
    "genai": "GenAI / LLMs",
    "langchain": "LangChain",
    "cybersecurity": "Cybersecurity",
    "networking": "Computer Networks",
    "system design": "System Design",
    "ci/cd": "CI/CD",
    "flutter": "Flutter",
    "react native": "React Native",
    "android": "Android",
    "kotlin": "Kotlin",
}

ROLE_CATALOG: Dict[str, Dict[str, Any]] = {
    "Full Stack Developer": {
        "core": ["HTML", "CSS", "JavaScript", "React.js", "Python", "REST APIs", "SQL", "Git"],
        "bonus": ["Node.js", "TypeScript", "Docker", "Tailwind CSS", "AWS", "System Design"],
        "salary": "₹6 – 14 LPA",
        "high_scope": True,
        "demand_tag": "🔥 Very High Demand",
        "growth": "+28% YoY hiring across Indian product startups & SaaS",
    },
    "AI / ML & GenAI Engineer": {
        "core": ["Python", "Machine Learning", "Deep Learning", "Pandas", "NumPy", "SQL", "Git"],
        "bonus": ["PyTorch", "TensorFlow", "GenAI / LLMs", "NLP", "FastAPI", "Docker"],
        "salary": "₹8 – 18 LPA",
        "high_scope": True,
        "demand_tag": "🚀 Explosive Growth (2026–2030)",
        "growth": "#1 fastest-growing engineering track across GCCs & AI labs",
    },
    "Cloud & DevOps Engineer": {
        "core": ["Linux", "Git", "Docker", "AWS", "CI/CD", "Python", "Computer Networks"],
        "bonus": ["Kubernetes", "Microsoft Azure", "Google Cloud", "SQL", "System Design"],
        "salary": "₹7.5 – 16 LPA",
        "high_scope": True,
        "demand_tag": "🔥 High-Scope Infrastructure Role",
        "growth": "Critical demand as enterprises scale cloud-native deployments",
    },
    "Data & Analytics Engineer": {
        "core": ["Python", "SQL", "Excel", "Pandas", "Statistics", "Power BI"],
        "bonus": ["Tableau", "NumPy", "Machine Learning", "AWS", "Git"],
        "salary": "₹5.5 – 12 LPA",
        "high_scope": True,
        "demand_tag": "📈 High Entry-Level Volume",
        "growth": "Strong fresher & internship hiring across fintech, e-commerce & consulting",
    },
    "Backend Python Engineer": {
        "core": ["Python", "Flask", "REST APIs", "SQL", "Git", "Data Structures"],
        "bonus": ["FastAPI", "Django", "PostgreSQL", "Docker", "Redis", "System Design"],
        "salary": "₹6.5 – 15 LPA",
        "high_scope": False,
        "demand_tag": "Steady Core Demand",
        "growth": "Core engineering role powering APIs, fintech & enterprise backends",
    },
    "Frontend React Developer": {
        "core": ["HTML", "CSS", "JavaScript", "React.js", "Tailwind CSS", "Git", "REST APIs"],
        "bonus": ["TypeScript", "Next.js", "GraphQL", "UI/UX"],
        "salary": "₹5 – 12 LPA",
        "high_scope": False,
        "demand_tag": "Consistent Startup Demand",
        "growth": "High volume of remote & product-focused frontend internships",
    },
    "Cybersecurity Analyst": {
        "core": ["Linux", "Computer Networks", "Cybersecurity", "Python", "SQL"],
        "bonus": ["AWS", "Docker", "Git", "C++"],
        "salary": "₹6 – 14 LPA",
        "high_scope": False,
        "demand_tag": "Specialized High-Trust Track",
        "growth": "Rising compliance and SOC security demand across banking & IT",
    },
    "Mobile App Developer": {
        "core": ["JavaScript", "React Native", "Git", "REST APIs", "SQL"],
        "bonus": ["Flutter", "Kotlin", "Android", "TypeScript", "Firebase"],
        "salary": "₹5.5 – 12 LPA",
        "high_scope": False,
        "demand_tag": "Consumer App Demand",
        "growth": "Strong demand in D2C, edtech, and consumer mobile startups",
    },
}


def normalize_skill(raw: str) -> str:
    cleaned = raw.strip()
    return SKILL_ALIASES.get(cleaned.lower(), cleaned)


def extract_skills_from_text(text: str) -> List[str]:
    found = []
    seen_lower = set()
    for alias, canonical in SKILL_ALIASES.items():
        pattern = r"(?<![A-Za-z0-9_])" + re.escape(alias) + r"(?![A-Za-z0-9_])"
        if re.search(pattern, text, flags=re.IGNORECASE):
            if canonical.lower() not in seen_lower:
                seen_lower.add(canonical.lower())
                found.append(canonical)
    return found


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/profile", methods=["GET"])
def get_profile():
    return jsonify(STUDENT_PROFILE)


# ==============================================================================
# 1. AI RESUME ANALYZER (Accurate Multi-Factor ATS Scoring)
# ==============================================================================

def compute_ats_score(text: str, target_role: str) -> Dict[str, Any]:
    clean_text = re.sub(r"\s+", " ", text).strip()
    words = clean_text.split()
    word_count = len(words)

    found_skills = extract_skills_from_text(clean_text)
    role_info = ROLE_CATALOG.get(target_role, ROLE_CATALOG["Full Stack Developer"])
    target_keywords = role_info["core"] + role_info["bonus"]

    # 1. Keyword & Role Alignment (40 pts)
    matched_role_kw = [s for s in found_skills if s in target_keywords]
    general_tech_bonus = min(10, len(found_skills) * 1.5)
    role_ratio = len(matched_role_kw) / max(1, len(role_info["core"]))
    keyword_score = min(40, int(round(role_ratio * 30 + general_tech_bonus)))

    # 2. Essential Resume Sections (25 pts)
    section_patterns = {
        "Summary / Objective": r"\b(summary|objective|profile|about me)\b",
        "Technical Skills": r"\b(skills|technologies|tech stack|technical skills)\b",
        "Experience / Internships": r"\b(experience|internship|employment|work history)\b",
        "Projects": r"\b(projects|personal projects|academic projects)\b",
        "Education": r"\b(education|b\.tech|b\.e|bachelor|university|college|cgpa|gpa)\b",
        "Certifications / Achievements": r"\b(certifications|certificates|achievements|awards|hackathon)\b",
    }
    present_sections = []
    missing_sections = []
    for sec_name, pat in section_patterns.items():
        if re.search(pat, clean_text, flags=re.IGNORECASE):
            present_sections.append(sec_name)
        else:
            missing_sections.append(sec_name)
    section_score = int(round((len(present_sections) / len(section_patterns)) * 25))

    # 3. Quantifiable Impact & Action Verbs (20 pts)
    action_verbs = re.findall(
        r"\b(developed|built|designed|implemented|optimized|deployed|engineered|created|led|reduced|increased|automated|integrated|architected|improved|launched)\b",
        clean_text,
        flags=re.IGNORECASE,
    )
    metrics = re.findall(
        r"(\b\d+%|\b\d+x\b|\b\d+\+\s*(?:users|projects|requests|students|clients|apis)|\b\d+\.\d+\s*(?:cgpa|gpa|ms|sec))",
        clean_text,
        flags=re.IGNORECASE,
    )
    verb_pts = min(10, len(set(v.lower() for v in action_verbs)) * 2)
    metric_pts = min(10, len(metrics) * 3)
    impact_score = verb_pts + metric_pts

    # 4. Formatting & Contact Signals (15 pts)
    has_email = bool(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", clean_text))
    has_phone = bool(re.search(r"(\+?\d{1,3}[-.\s]?)?\(?\d{3,5}\)?[-.\s]?\d{3,5}[-.\s]?\d{3,5}", clean_text))
    has_links = bool(re.search(r"(github\.com|linkedin\.com|portfolio|leetcode|geeksforgeeks)", clean_text, flags=re.IGNORECASE))
    length_ok = 120 <= word_count <= 1100

    format_score = 0
    if has_email:
        format_score += 4
    if has_phone:
        format_score += 3
    if has_links:
        format_score += 4
    if length_ok:
        format_score += 4
    elif word_count >= 50:
        format_score += 2

    total_score = max(15, min(98, keyword_score + section_score + impact_score + format_score))

    strengths = []
    if len(found_skills) >= 5:
        strengths.append(f"Strong technical keyword density ({len(found_skills)} recognized skills detected).")
    if len(present_sections) >= 4:
        strengths.append(f"Well-structured layout with {len(present_sections)}/6 standard ATS sections.")
    if metrics:
        strengths.append(f"Includes {len(metrics)} quantifiable impact metric(s) that recruiters look for.")
    if has_links:
        strengths.append("Includes verifiable developer profile links (GitHub / LinkedIn).")
    if not strengths:
        strengths.append("Clean readable text extracted successfully for ATS parsing.")

    improvements = []
    if missing_sections:
        improvements.append(f"Add missing ATS sections: {', '.join(missing_sections[:3])}.")
    missing_core = [s for s in role_info["core"] if s not in found_skills]
    if missing_core:
        improvements.append(f"Include key {target_role} skills: {', '.join(missing_core[:4])}.")
    if len(metrics) < 2:
        improvements.append("Quantify project outcomes (e.g., 'Reduced API latency by 35%' or 'Served 200+ users').")
    if not has_links:
        improvements.append("Add clickable GitHub and LinkedIn URLs in the resume header.")
    if word_count < 150:
        improvements.append("Resume content is too brief; expand project descriptions with tech stack & architecture details.")

    if total_score >= 80:
        rating = "Excellent ATS Match"
    elif total_score >= 65:
        rating = "Good — Needs Minor Optimization"
    elif total_score >= 45:
        rating = "Average — Missing Key Role Signals"
    else:
        rating = "Low ATS Readiness — Needs Restructuring"

    summary = (
        f"Analyzed {word_count} words against '{target_role}' benchmarks. "
        f"Matched {len(matched_role_kw)}/{len(role_info['core'])} core role skills and {len(present_sections)}/6 standard ATS sections."
    )

    return {
        "ats_score": total_score,
        "rating": rating,
        "word_count": word_count,
        "found_skills": found_skills,
        "breakdown": {
            "keywords": {"score": keyword_score, "max": 40},
            "sections": {"score": section_score, "max": 25},
            "impact": {"score": impact_score, "max": 20},
            "formatting": {"score": format_score, "max": 15},
        },
        "strengths": strengths,
        "improvements": improvements,
        "summary": summary,
    }


@app.route("/api/analyze-resume", methods=["POST"])
def analyze_resume():
    extracted_text = request.form.get("resume_text", "").strip()
    target_role = request.form.get("target_role", STUDENT_PROFILE["target_role"])

    if "resume" in request.files:
        file = request.files["resume"]
        if file and file.filename:
            fname = file.filename.lower()
            if fname.endswith(".pdf"):
                try:
                    reader = pypdf.PdfReader(file)
                    pdf_chunks = [page.extract_text() or "" for page in reader.pages]
                    extracted_text = "\n".join(pdf_chunks).strip()
                except Exception as e:
                    return jsonify({"error": f"Could not parse PDF: {str(e)}"}), 400
            elif fname.endswith(".txt"):
                extracted_text = file.read().decode("utf-8", errors="ignore").strip()

    if not extracted_text:
        return jsonify({
            "error": "Please upload a readable PDF/TXT resume or paste your resume text to run an accurate ATS scan."
        }), 400

    result = compute_ats_score(extracted_text, target_role)

    if result["found_skills"]:
        STUDENT_PROFILE["skills"] = result["found_skills"]
    STUDENT_PROFILE["ats_score"] = result["ats_score"]

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", extracted_text)
    if email_match:
        STUDENT_PROFILE["email"] = email_match.group(0)

    return jsonify(result)


# ==============================================================================
# 2. AI CAREER MATCH (High-Scope Careers + All Suited Career Options)
# ==============================================================================

@app.route("/api/career-match", methods=["GET"])
def career_match():
    user_skills_lower = {s.lower() for s in STUDENT_PROFILE["skills"]}
    high_scope_careers = []
    all_careers = []

    for role_name, info in ROLE_CATALOG.items():
        core = info["core"]
        bonus = info["bonus"]
        matched_core = [s for s in core if s.lower() in user_skills_lower]
        matched_bonus = [s for s in bonus if s.lower() in user_skills_lower]
        missing_core = [s for s in core if s.lower() not in user_skills_lower]

        raw_pct = ((len(matched_core) * 1.0 + len(matched_bonus) * 0.4) / max(1, len(core))) * 100
        match_pct = max(25, min(96, int(round(raw_pct))))

        entry = {
            "title": role_name,
            "match_percent": match_pct,
            "salary": info["salary"],
            "demand_tag": info["demand_tag"],
            "growth": info["growth"],
            "high_scope": info["high_scope"],
            "matched_skills": matched_core + matched_bonus,
            "next_skills": missing_core[:3],
        }
        all_careers.append(entry)
        if info["high_scope"]:
            high_scope_careers.append(entry)

    high_scope_careers.sort(key=lambda x: x["match_percent"], reverse=True)
    all_careers.sort(key=lambda x: x["match_percent"], reverse=True)

    return jsonify({
        "user_skills": STUDENT_PROFILE["skills"],
        "high_scope_careers": high_scope_careers,
        "all_careers": all_careers,
    })


# ==============================================================================
# 3. SMART SKILL GAP ANALYZER
# ==============================================================================

@app.route("/api/skill-gap", methods=["GET"])
def skill_gap():
    role = request.args.get("role", STUDENT_PROFILE["target_role"]).strip()
    if not role:
        role = STUDENT_PROFILE["target_role"]
    STUDENT_PROFILE["target_role"] = role

    if role in ROLE_CATALOG:
        core_req = ROLE_CATALOG[role]["core"]
        bonus_req = ROLE_CATALOG[role]["bonus"]
    else:
        ai_role = call_gemini_json(
            f"For the tech role '{role}', return JSON with keys 'core' (list of 7 essential skills) and 'bonus' (list of 5 nice-to-have skills)."
        )
        if ai_role and isinstance(ai_role, dict) and "core" in ai_role:
            core_req = [normalize_skill(s) for s in ai_role["core"]]
            bonus_req = [normalize_skill(s) for s in ai_role.get("bonus", [])]
        else:
            core_req = ["Python", "Git", "SQL", "REST APIs", "Data Structures", "Linux"]
            bonus_req = ["Docker", "AWS", "System Design", "CI/CD"]

    user_skills = STUDENT_PROFILE["skills"]
    user_skills_lower = {s.lower() for s in user_skills}

    matched_core = [s for s in core_req if s.lower() in user_skills_lower]
    matched_bonus = [s for s in bonus_req if s.lower() in user_skills_lower]
    missing_core = [s for s in core_req if s.lower() not in user_skills_lower]
    missing_bonus = [s for s in bonus_req if s.lower() not in user_skills_lower]

    STUDENT_PROFILE["missing_skills"] = missing_core + missing_bonus

    weighted_total = len(core_req) * 2 + len(bonus_req) * 1
    weighted_earned = len(matched_core) * 2 + len(matched_bonus) * 1
    match_percent = int(round((weighted_earned / max(1, weighted_total)) * 100))

    return jsonify({
        "role": role,
        "match_percent": match_percent,
        "user_skills": user_skills,
        "matched_skills": matched_core + matched_bonus,
        "missing_core": missing_core,
        "missing_bonus": missing_bonus,
        "available_roles": list(ROLE_CATALOG.keys()),
    })


# ==============================================================================
# 4. AI LEARNING ROADMAP GENERATOR (Structured Step-by-Step Milestones)
# ==============================================================================

@app.route("/api/roadmap", methods=["GET"])
def get_roadmap():
    role = request.args.get("role", STUDENT_PROFILE["target_role"])
    duration = request.args.get("duration", "4-Week Fast Track")
    STUDENT_PROFILE["target_role"] = role

    user_skills = STUDENT_PROFILE["skills"]
    missing = STUDENT_PROFILE["missing_skills"] or ["React.js", "REST APIs", "SQL", "Docker"]

    ai_roadmap = call_gemini_json(
        f"""Create a structured 4-phase learning roadmap for a student targeting '{role}' ({duration}).
        Current skills: {user_skills}. Missing skills to master: {missing}.
        Return a JSON list of 4 objects, each with keys:
        'phase' (e.g. 'Week 1' or 'Phase 1 (Weeks 1-2)'),
        'milestone' (clear goal title),
        'skills_covered' (list of 2-3 specific skills),
        'tools_to_learn' (list of 3-4 concrete libraries/tools/platforms),
        'action_steps' (list of 3 concrete hands-on tasks),
        'deliverable' (1 tangible output to prove mastery)."""
    )

    if ai_roadmap and isinstance(ai_roadmap, list):
        return jsonify({"role": role, "duration": duration, "roadmap": ai_roadmap})

    s1 = missing[0] if len(missing) > 0 else "Core Framework Architecture"
    s2 = missing[1] if len(missing) > 1 else "API & Database Integration"
    s3 = missing[2] if len(missing) > 2 else "Cloud Deployment & CI/CD"
    s4 = missing[3] if len(missing) > 3 else "System Design & Testing"

    is_8w = "8-Week" in duration
    labels = (
        ["Weeks 1–2", "Weeks 3–4", "Weeks 5–6", "Weeks 7–8"]
        if is_8w
        else ["Week 1", "Week 2", "Week 3", "Week 4"]
    )

    roadmap = [
        {
            "phase": labels[0],
            "milestone": f"Master {s1} Fundamentals & Core Patterns",
            "skills_covered": [s1, "Clean Code & Modular Design"],
            "tools_to_learn": ["Official Docs", "VS Code", "Git & GitHub", s1],
            "action_steps": [
                f"Complete structured hands-on modules covering core syntax, architecture, and best practices of {s1}.",
                f"Build 3 isolated mini-exercises combining {user_skills[0] if user_skills else 'Python'} with {s1}.",
                "Push clean, documented code to a dedicated GitHub learning repository.",
            ],
            "deliverable": f"Working {s1} Starter Kit repository with README & unit checks",
        },
        {
            "phase": labels[1],
            "milestone": f"Build Data Layer & {s2} Workflows",
            "skills_covered": [s2, "Authentication & Error Handling"],
            "tools_to_learn": ["Postman / Thunder Client", "PostgreSQL / SQLite", s2, "JSON Schema"],
            "action_steps": [
                f"Design normalized schemas and implement full CRUD + validation workflows using {s2}.",
                "Add JWT/session authentication, structured error handling, and rate-limiting.",
                "Test all endpoints with automated edge-case payloads.",
            ],
            "deliverable": f"Documented {s2} Service with Postman collection",
        },
        {
            "phase": labels[2],
            "milestone": f"Production Packaging with {s3}",
            "skills_covered": [s3, "Environment & Secrets Management"],
            "tools_to_learn": ["Docker", "Render / Railway / Vercel", "GitHub Actions", s3],
            "action_steps": [
                f"Containerize or configure production build scripts using {s3}.",
                "Set up environment variables, logging, and automated health-check routes.",
                "Deploy a live staging URL and benchmark response times.",
            ],
            "deliverable": "Live cloud-deployed application URL with CI/CD pipeline",
        },
        {
            "phase": labels[3],
            "milestone": f"Capstone Integration ({s4}) & Interview Readiness",
            "skills_covered": [s4, "Technical Storytelling & Resume Metrics"],
            "tools_to_learn": ["System Architecture Diagrams", "Pytest / Jest", "SkillBridge Mock Interview"],
            "action_steps": [
                f"Integrate {s1}, {s2}, and {s3} into one end-to-end capstone tailored for {role}.",
                "Measure latency/accuracy improvements and add quantified bullets to your ATS resume.",
                "Complete 2 full Hard-level AI Mock Interviews on SkillBridge.",
            ],
            "deliverable": f"Portfolio-ready {role} Capstone + Updated ATS Resume",
        },
    ]

    return jsonify({"role": role, "duration": duration, "roadmap": roadmap})


# ==============================================================================
# 5. PERSONALIZED PROJECT IDEAS (Strictly Tailored to User's Resume Stack)
# ==============================================================================

@app.route("/api/projects", methods=["GET", "POST"])
def get_projects():
    user_skills = STUDENT_PROFILE["skills"] or ["Python", "HTML", "CSS", "Git"]
    target_role = STUDENT_PROFILE["target_role"]
    missing = STUDENT_PROFILE["missing_skills"] or ["REST APIs", "SQL"]

    ai_projects = call_gemini_json(
        f"""Generate 4 practical, resume-worthy software project ideas strictly built using the user's extracted resume skills: {user_skills}, plus 1 stretch skill from {missing[:2]} for a '{target_role}' role.
        Return a JSON list of 4 objects, each with keys:
        'title' (project name),
        'difficulty' ('Beginner', 'Intermediate', or 'Advanced'),
        'resume_skills_used' (subset of {user_skills} used in this project),
        'stretch_skill' (1 skill from {missing} learned by building it),
        'description' (2 concise sentences on what it does & architecture),
        'resume_bullet' (1 quantified ATS-ready bullet point to put on a resume)."""
    )

    if ai_projects and isinstance(ai_projects, list):
        return jsonify({
            "user_skills": user_skills,
            "target_role": target_role,
            "projects": ai_projects,
        })

    s_set = {s.lower() for s in user_skills}
    primary_lang = next((s for s in user_skills if s in ["Python", "JavaScript", "TypeScript", "Java", "C++"]), user_skills[0])
    web_skills = [s for s in user_skills if s in ["Python", "Flask", "Django", "FastAPI", "JavaScript", "React.js", "Node.js", "HTML", "CSS", "Tailwind CSS"]]
    data_skills = [s for s in user_skills if s in ["Python", "SQL", "MySQL", "PostgreSQL", "MongoDB", "Pandas", "NumPy", "Machine Learning", "Excel", "Power BI"]]

    stack_1 = web_skills[:4] if len(web_skills) >= 2 else user_skills[:4]
    stack_2 = data_skills[:4] if len(data_skills) >= 2 else user_skills[:4]
    stretch_1 = missing[0] if len(missing) > 0 else "REST APIs"
    stretch_2 = missing[1] if len(missing) > 1 else "Docker"

    projects = [
        {
            "title": f"Real-Time Campus Placement & Internship Aggregator ({' + '.join(stack_1[:2])})",
            "difficulty": "Intermediate",
            "resume_skills_used": stack_1,
            "stretch_skill": stretch_1,
            "description": f"Built directly with {', '.join(stack_1)}, this full-stack portal scrapes/indexes verified off-campus drives, filters eligibility by CGPA/branch, and integrates {stretch_1} for instant alerts.",
            "resume_bullet": f"Engineered a placement portal using {', '.join(stack_1)} and {stretch_1}, indexing 500+ listings with sub-120ms search filtering.",
        },
        {
            "title": f"Automated Log & Performance Anomaly Analyzer in {primary_lang}",
            "difficulty": "Intermediate",
            "resume_skills_used": stack_2,
            "stretch_skill": stretch_2,
            "description": f"Leverages {', '.join(stack_2)} to ingest server/application logs, detect latency spikes or error patterns, and export actionable health reports containerized via {stretch_2}.",
            "resume_bullet": f"Developed an automated diagnostic pipeline in {', '.join(stack_2)} with {stretch_2}, reducing manual incident triage time by 45%.",
        },
        {
            "title": "Smart Resume-to-JD Semantic Matcher & Keyword Optimizer",
            "difficulty": "Beginner",
            "resume_skills_used": user_skills[:4],
            "stretch_skill": stretch_1,
            "description": f"Uses your core stack ({', '.join(user_skills[:4])}) to parse job descriptions, compute cosine/keyword overlap against candidate resumes, and suggest missing action verbs.",
            "resume_bullet": f"Built an ATS keyword analyzer using {', '.join(user_skills[:4])}, improving simulated resume-JD match scores by an average of 32%.",
        },
        {
            "title": "Collaborative Developer Snippet & Code Review Hub",
            "difficulty": "Advanced",
            "resume_skills_used": list(dict.fromkeys(stack_1 + ["Git"]))[:5],
            "stretch_skill": stretch_2,
            "description": f"A multi-user code sharing and versioned review workspace powered by {', '.join(stack_1[:3])}, Git diff tracking, and automated static linting.",
            "resume_bullet": f"Architected a collaborative code-review platform with {', '.join(stack_1[:3])} and {stretch_2}, supporting 100+ concurrent snippet revisions.",
        },
    ]

    if "machine learning" in s_set or "pandas" in s_set:
        projects[1]["title"] = f"Predictive Student Dropout & Skill Readiness Engine ({', '.join(stack_2[:3])})"

    return jsonify({
        "user_skills": user_skills,
        "target_role": target_role,
        "projects": projects,
    })


# ==============================================================================
# 6. CODING ASSESSMENT MODULE (Real Sandboxed Test Case Evaluation)
# ==============================================================================

CODING_PROBLEMS: Dict[str, Dict[str, Any]] = {
    "two_sum": {
        "id": "two_sum",
        "title": "Two Sum Indices",
        "difficulty": "Easy",
        "description": "Given a list of integers `nums` and an integer `target`, return the indices `[i, j]` (`i < j`) of the two numbers such that they add up to `target`. Assume exactly one valid solution exists.",
        "examples": "Input: nums = [2, 7, 11, 15], target = 9  →  Output: [0, 1]",
        "func_name": "two_sum",
        "starter_code": "def two_sum(nums, target):\n    # Write your O(n) hash-map solution here\n    seen = {}\n    for i, num in enumerate(nums):\n        diff = target - num\n        if diff in seen:\n            return [seen[diff], i]\n        seen[num] = i\n    return []\n",
        "test_cases": [
            {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
            {"args": [[3, 2, 4], 6], "expected": [1, 2]},
            {"args": [[3, 3], 6], "expected": [0, 1]},
            {"args": [[-1, -2, -3, -4, -5], -8], "expected": [2, 4]},
        ],
    },
    "valid_parentheses": {
        "id": "valid_parentheses",
        "title": "Valid Brackets Validator",
        "difficulty": "Medium",
        "description": "Given a string `s` containing only `'('`, `')'`, `'{'`, `'}'`, `'['` and `']'`, return `True` if the input string has properly closed and nested brackets, else `False`.",
        "examples": "Input: s = '({[]})'  →  Output: True  |  Input: s = '([)]'  →  Output: False",
        "func_name": "is_valid_brackets",
        "starter_code": "def is_valid_brackets(s):\n    # Use a stack to validate matching brackets\n    stack = []\n    pairs = {')': '(', '}': '{', ']': '['}\n    for ch in s:\n        if ch in pairs.values():\n            stack.append(ch)\n        elif ch in pairs:\n            if not stack or stack.pop() != pairs[ch]:\n                return False\n    return len(stack) == 0\n",
        "test_cases": [
            {"args": ["()"], "expected": True},
            {"args": ["({[]})"], "expected": True},
            {"args": ["([)]"], "expected": False},
            {"args": ["((("], "expected": False},
            {"args": [""], "expected": True},
        ],
    },
    "longest_unique_substring": {
        "id": "longest_unique_substring",
        "title": "Longest Substring Without Repeating Characters",
        "difficulty": "Medium",
        "description": "Given a string `s`, find and return the integer length of the longest contiguous substring without duplicate characters.",
        "examples": "Input: s = 'abcabcbb'  →  Output: 3 ('abc')",
        "func_name": "length_of_longest_substring",
        "starter_code": "def length_of_longest_substring(s):\n    # Sliding window approach\n    last_seen = {}\n    left = 0\n    best = 0\n    for right, ch in enumerate(s):\n        if ch in last_seen and last_seen[ch] >= left:\n            left = last_seen[ch] + 1\n        last_seen[ch] = right\n        best = max(best, right - left + 1)\n    return best\n",
        "test_cases": [
            {"args": ["abcabcbb"], "expected": 3},
            {"args": ["bbbbb"], "expected": 1},
            {"args": ["pwwkew"], "expected": 3},
            {"args": [""], "expected": 0},
            {"args": ["dvdf"], "expected": 3},
        ],
    },
    "merge_intervals": {
        "id": "merge_intervals",
        "title": "Merge Overlapping Intervals",
        "difficulty": "Hard",
        "description": "Given a list of intervals `[[start, end], ...]`, merge all overlapping intervals and return a sorted list of non-overlapping intervals covering all input ranges.",
        "examples": "Input: [[1,3],[2,6],[8,10],[15,18]]  →  Output: [[1,6],[8,10],[15,18]]",
        "func_name": "merge_intervals",
        "starter_code": "def merge_intervals(intervals):\n    if not intervals:\n        return []\n    intervals.sort(key=lambda x: x[0])\n    merged = [intervals[0]]\n    for start, end in intervals[1:]:\n        if start <= merged[-1][1]:\n            merged[-1][1] = max(merged[-1][1], end)\n        else:\n            merged.append([start, end])\n    return merged\n",
        "test_cases": [
            {"args": [[[1, 3], [2, 6], [8, 10], [15, 18]]], "expected": [[1, 6], [8, 10], [15, 18]]},
            {"args": [[[1, 4], [4, 5]]], "expected": [[1, 5]]},
            {"args": [[[5, 7], [1, 3], [2, 4]]], "expected": [[1, 4], [5, 7]]},
            {"args": [[]], "expected": []},
        ],
    },
}

FORBIDDEN_AST_NODES = (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)
FORBIDDEN_NAMES = {
    "__import__", "eval", "exec", "compile", "open", "input",
    "os", "sys", "subprocess", "socket", "shutil", "pathlib", "globals", "locals", "vars", "dir",
}


def validate_code_safety(code: str) -> Optional[str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"SyntaxError on line {e.lineno}: {e.msg}"

    for node in ast.walk(tree):
        if isinstance(node, FORBIDDEN_AST_NODES):
            return "Security Policy: Import statements are disabled in the assessment sandbox."
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            return f"Security Policy: Use of '{node.id}' is restricted in the assessment sandbox."
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            return "Security Policy: Access to dunder attributes is restricted."
    return None


def _sandbox_worker(code: str, func_name: str, test_cases: List[Dict[str, Any]], queue: multiprocessing.Queue):
    safe_builtins = {
        "len": len, "range": range, "enumerate": enumerate, "zip": zip,
        "min": min, "max": max, "sum": sum, "sorted": sorted, "reversed": reversed,
        "abs": abs, "all": all, "any": any, "int": int, "float": float,
        "str": str, "bool": bool, "list": list, "dict": dict, "set": set, "tuple": tuple,
        "isinstance": isinstance, "ValueError": ValueError, "TypeError": TypeError,
    }
    env: Dict[str, Any] = {"__builtins__": safe_builtins}
    try:
        exec(code, env, env)
        if func_name not in env or not callable(env[func_name]):
            queue.put({"error": f"Function '{func_name}' was not found. Keep the exact function signature."})
            return

        fn = env[func_name]
        results = []
        for idx, tc in enumerate(test_cases, start=1):
            args_copy = json.loads(json.dumps(tc["args"]))
            actual = fn(*args_copy)
            passed = actual == tc["expected"]
            results.append({
                "case": idx,
                "input": str(tc["args"]),
                "expected": str(tc["expected"]),
                "actual": str(actual),
                "passed": passed,
            })
        queue.put({"results": results})
    except Exception as e:
        queue.put({"error": f"Runtime Error: {type(e).__name__}: {str(e)}"})


@app.route("/api/coding/problems", methods=["GET"])
def get_coding_problems():
    problems_list = [
        {
            "id": p["id"],
            "title": p["title"],
            "difficulty": p["difficulty"],
            "description": p["description"],
            "examples": p["examples"],
            "starter_code": p["starter_code"],
        }
        for p in CODING_PROBLEMS.values()
    ]
    return jsonify({
        "problems": problems_list,
        "verified": STUDENT_PROFILE["verified_coding"],
        "solved": STUDENT_PROFILE["solved_problems"],
    })


@app.route("/api/coding/verify", methods=["POST"])
def verify_coding():
    data = request.json or {}
    problem_id = data.get("problem_id", "two_sum")
    code = data.get("code", "")

    problem = CODING_PROBLEMS.get(problem_id, CODING_PROBLEMS["two_sum"])
    if not code.strip():
        return jsonify({"passed": False, "score": 0, "message": "Editor is empty. Write your solution first.", "test_results": []})

    safety_err = validate_code_safety(code)
    if safety_err:
        return jsonify({"passed": False, "score": 0, "message": safety_err, "test_results": []})

    queue: multiprocessing.Queue = multiprocessing.Queue()
    proc = multiprocessing.Process(
        target=_sandbox_worker,
        args=(code, problem["func_name"], problem["test_cases"], queue),
    )
    proc.start()
    proc.join(timeout=3.0)

    if proc.is_alive():
        proc.terminate()
        proc.join()
        return jsonify({
            "passed": False,
            "score": 0,
            "message": "Time Limit Exceeded (3.0s). Optimize your algorithm to avoid infinite loops or O(n²) bottlenecks.",
            "test_results": [],
        })

    outcome = queue.get() if not queue.empty() else {"error": "Execution failed unexpectedly."}
    if "error" in outcome:
        return jsonify({"passed": False, "score": 0, "message": outcome["error"], "test_results": []})

    test_results = outcome["results"]
    passed_count = sum(1 for r in test_results if r["passed"])
    total_count = len(test_results)
    all_passed = passed_count == total_count
    score = int(round((passed_count / max(1, total_count)) * 100))

    if all_passed:
        STUDENT_PROFILE["verified_coding"] = True
        STUDENT_PROFILE["coding_score"] = max(STUDENT_PROFILE["coding_score"], score)
        if problem_id not in STUDENT_PROFILE["solved_problems"]:
            STUDENT_PROFILE["solved_problems"].append(problem_id)

    feedback = (
        f"All {total_count}/{total_count} test cases passed! Verified Coder status active."
        if all_passed
        else f"Passed {passed_count}/{total_count} test cases. Inspect failed edge cases below and retry."
    )

    return jsonify({
        "passed": all_passed,
        "score": score,
        "message": feedback,
        "test_results": test_results,
    })


# ==============================================================================
# 7. AI MOCK INTERVIEW (Continuous Adaptive Loop: Easy -> Medium -> Hard)
# ==============================================================================

INTERVIEW_STATE: Dict[str, Any] = {
    "active": False,
    "role": "Full Stack Developer",
    "difficulty": "Easy",
    "question_num": 1,
    "current_question": "Tell me briefly about a technical project you built recently and the core architecture behind it.",
    "history": [],
}

QUESTION_BANK: Dict[str, Dict[str, List[str]]] = {
    "Full Stack Developer": {
        "Easy": [
            "What is the difference between HTTP GET and POST methods, and when do you use status codes 200, 201, 400, and 401?",
            "Explain how the Virtual DOM works in React or how server-side templates render dynamic data.",
            "What is CORS (Cross-Origin Resource Sharing) and why do browsers enforce it?",
        ],
        "Medium": [
            "How do you design secure user authentication using JWTs, and where should tokens be stored on the client to prevent XSS/CSRF?",
            "Explain the difference between SQL indexing and query optimization. How would you speed up a slow SELECT query?",
            "REST API vs GraphQL: explain trade-offs around over-fetching, caching, and versioning in a production app.",
        ],
        "Hard": [
            "Design a URL shortener or notification service handling 10,000 requests/sec. Discuss database partitioning, caching (Redis), and rate limiting.",
            "How would you handle distributed transactions or prevent race conditions when two users book the last ticket simultaneously?",
            "Walk through debugging a memory leak and high p99 latency in a containerized Python/Node backend under peak traffic.",
        ],
    },
    "AI / ML & GenAI Engineer": {
        "Easy": [
            "Explain the bias-variance tradeoff in machine learning with a practical example.",
            "What is the difference between precision, recall, and F1-score, and when is accuracy misleading?",
            "How do embeddings represent semantic meaning in text search or RAG pipelines?",
        ],
        "Medium": [
            "Walk through designing a Retrieval-Augmented Generation (RAG) system. How do you handle chunking, vector search, and hallucinations?",
            "Compare L1 (Lasso) and L2 (Ridge) regularization and their impact on feature weights.",
            "How do you detect and mitigate data drift once an ML model is deployed in production?",
        ],
        "Hard": [
            "Compare LoRA/QLoRA fine-tuning vs prompt engineering vs RAG for domain-specific enterprise LLM deployment under latency budgets.",
            "Explain self-attention time/memory complexity in Transformers and how KV-caching optimizes inference throughput.",
            "Design an end-to-end fraud detection ML pipeline processing real-time streaming transactions with sub-50ms SLA.",
        ],
    },
    "Data & Analytics Engineer": {
        "Easy": [
            "Explain the difference between INNER JOIN, LEFT JOIN, and FULL OUTER JOIN with an example.",
            "How do you handle missing values and outliers in a messy dataset before analysis?",
            "What is the difference between WHERE and HAVING clauses in SQL?",
        ],
        "Medium": [
            "Explain SQL Window Functions (`ROW_NUMBER`, `RANK`, `LAG`) and how you would compute a 7-day rolling revenue average.",
            "Star Schema vs Snowflake Schema: when would you choose each in a data warehouse?",
            "How do you validate data quality and prevent duplicate records in an automated ETL pipeline?",
        ],
        "Hard": [
            "Design an incremental ETL pipeline ingesting 50M daily e-commerce events into a warehouse with idempotency and late-arriving data handling.",
            "How would you diagnose and optimize a slow analytical query scanning a 500M-row partitioned table?",
            "Explain Slowly Changing Dimensions (SCD Type 1 vs Type 2) and implement Type 2 logic conceptually.",
        ],
    },
}


def generate_next_interview_question(role: str, difficulty: str, history: List[Dict[str, Any]]) -> str:
    asked = [h["question"] for h in history]
    ai_q = call_gemini_text(
        f"""You are a senior technical interviewer interviewing a candidate for '{role}'.
        Current difficulty level: {difficulty} (Easy = fundamentals, Medium = practical architecture/debugging, Hard = system design/scalability/edge cases).
        Questions already asked (DO NOT repeat): {asked}.
        Previous candidate performance summary: {history[-1]['score'] if history else 'First question'}/100.
        Ask ONE clear, realistic, high-signal technical interview question appropriate for '{difficulty}' difficulty. Return ONLY the question text."""
    )
    if ai_q:
        return ai_q

    role_bank = QUESTION_BANK.get(role, QUESTION_BANK["Full Stack Developer"])
    pool = role_bank.get(difficulty, role_bank["Easy"])
    for q in pool:
        if q not in asked:
            return q
    idx = len(history) % len(pool)
    return f"[Follow-up Deep Dive] {pool[idx]}"


@app.route("/api/mock-interview/start", methods=["POST"])
def start_mock_interview():
    data = request.json or {}
    role = data.get("role", STUDENT_PROFILE["target_role"])
    STUDENT_PROFILE["target_role"] = role

    first_q = generate_next_interview_question(role, "Easy", [])
    INTERVIEW_STATE.update({
        "active": True,
        "role": role,
        "difficulty": "Easy",
        "question_num": 1,
        "current_question": first_q,
        "history": [],
    })
    return jsonify({
        "question_num": 1,
        "difficulty": "Easy",
        "question": first_q,
        "role": role,
    })


@app.route("/api/mock-interview/answer", methods=["POST"])
def evaluate_mock_interview():
    data = request.json or {}
    answer = data.get("answer", "").strip()
    if not answer:
        return jsonify({"error": "Please enter your answer before submitting."}), 400

    role = INTERVIEW_STATE["role"]
    curr_diff = INTERVIEW_STATE["difficulty"]
    curr_q = INTERVIEW_STATE["current_question"]
    q_num = INTERVIEW_STATE["question_num"]

    ai_eval = call_gemini_json(
        f"""You are a senior technical interviewer for '{role}'.
        Question ({curr_diff} level): "{curr_q}"
        Candidate Answer (may be in English or Hinglish): "{answer}"
        Evaluate strictly and return JSON with keys:
        'score' (integer 0-100 based on technical accuracy, depth, and clarity),
        'feedback' (2-3 sentences of constructive technical feedback),
        'corporate_english' (polished, executive-ready Corporate English version of their answer)."""
    )

    if ai_eval and isinstance(ai_eval, dict) and "score" in ai_eval:
        score = max(10, min(100, int(ai_eval["score"])))
        feedback = ai_eval.get("feedback", "Solid attempt. Expand on edge cases and trade-offs.")
        corporate_english = ai_eval.get("corporate_english", answer)
    else:
        words = answer.split()
        tech_hits = len(extract_skills_from_text(answer))
        has_example = bool(re.search(r"\b(for example|such as|because|therefore|latency|cache|index|api|database|token|complexity|scale)\b", answer, re.I))
        score = min(96, max(30, 35 + len(words) * 2 + tech_hits * 7 + (12 if has_example else 0)))
        feedback = (
            f"Good technical foundation ({len(words)} words, {tech_hits} technical concepts referenced). "
            + ("Strong use of concrete engineering reasoning!" if has_example else "Tip: Include concrete trade-offs, edge cases, or metrics to score 85+.")
        )
        corporate_english = (
            f"In production systems, I approach this by analyzing core architectural trade-offs first. "
            f"Specifically, {answer[0].lower() + answer[1:] if len(answer) > 1 else answer} — ensuring scalability, low latency, and maintainability."
        )

    INTERVIEW_STATE["history"].append({
        "question_num": q_num,
        "difficulty": curr_diff,
        "question": curr_q,
        "answer": answer,
        "score": score,
    })

    levels = ["Easy", "Medium", "Hard"]
    idx = levels.index(curr_diff)
    if score >= 75 and idx < 2:
        next_diff = levels[idx + 1]
    elif score < 45 and idx > 0:
        next_diff = levels[idx - 1]
    else:
        next_diff = curr_diff

    next_q_num = q_num + 1
    next_q = generate_next_interview_question(role, next_diff, INTERVIEW_STATE["history"])

    INTERVIEW_STATE.update({
        "difficulty": next_diff,
        "question_num": next_q_num,
        "current_question": next_q,
    })

    return jsonify({
        "score": score,
        "feedback": feedback,
        "corporate_english": corporate_english,
        "next_question_num": next_q_num,
        "next_difficulty": next_diff,
        "next_question": next_q,
        "total_answered": len(INTERVIEW_STATE["history"]),
    })


@app.route("/api/mock-interview/end", methods=["POST"])
def end_mock_interview():
    history = INTERVIEW_STATE["history"]
    if not history:
        return jsonify({
            "total_questions": 0,
            "average_score": 0,
            "highest_difficulty": INTERVIEW_STATE["difficulty"],
            "summary": "Session ended before answering any questions. Start a new session anytime!",
        })

    avg_score = int(round(sum(h["score"] for h in history) / len(history)))
    highest_diff = "Hard" if any(h["difficulty"] == "Hard" for h in history) else (
        "Medium" if any(h["difficulty"] == "Medium" for h in history) else "Easy"
    )
    INTERVIEW_STATE["active"] = False

    return jsonify({
        "total_questions": len(history),
        "average_score": avg_score,
        "highest_difficulty": highest_diff,
        "summary": (
            f"Completed {len(history)} adaptive interview rounds for {INTERVIEW_STATE['role']} "
            f"reaching {highest_diff} difficulty with an average score of {avg_score}/100."
        ),
        "history": history,
    })


# ==============================================================================
# 8. SARATHI AI (Full ChatGPT / Gemini-Style Multi-Turn Chatbot)
# ==============================================================================

CHAT_HISTORY: List[Dict[str, str]] = []


@app.route("/api/chat", methods=["POST"])
def chat():
    msg = (request.json or {}).get("message", "").strip()
    if not msg:
        return jsonify({"reply": "Kripya apna sawal type karein!"})

    sys_prompt = (
        "You are Sarathi AI, a highly intelligent, helpful, and conversational AI assistant inside SkillBridge "
        "(similar to ChatGPT and Gemini). You can answer ANY question clearly — coding, debugging, career advice, "
        "resume tips, interview prep, general knowledge, or tech concepts.\n"
        f"Current Student Context (use only when relevant): Name={STUDENT_PROFILE['name']}, "
        f"Target Role={STUDENT_PROFILE['target_role']}, Skills={STUDENT_PROFILE['skills']}, "
        f"Missing Skills={STUDENT_PROFILE['missing_skills']}, ATS Score={STUDENT_PROFILE['ats_score']}%, "
        f"Verified Coder={STUDENT_PROFILE['verified_coding']}.\n"
        "Match the user's language naturally (Hindi, Hinglish, or English). Give detailed, well-structured, "
        "and genuinely useful answers — never give generic scripted replies."
    )

    CHAT_HISTORY.append({"role": "user", "text": msg})
    recent_history = CHAT_HISTORY[-16:]

    reply = call_gemini_chat(recent_history, system_instruction=sys_prompt)

    if reply and not reply.startswith(("ERROR:", "API Error")):
        CHAT_HISTORY.append({"role": "model", "text": reply})
    else:
        CHAT_HISTORY.pop()

    return jsonify({"reply": reply})


@app.route("/api/chat/reset", methods=["POST"])
def reset_chat():
    CHAT_HISTORY.clear()
    return jsonify({"status": "cleared"})


# ==============================================================================
# 9. LIVE INTERNSHIP FINDER (Auto-Updated with Real Date + 6-Hour Cache)
# ==============================================================================

DEFAULT_INTERNSHIPS = {
    "tech": [
        {
            "title": "Software Development & AI/Cloud Skilling Intern (AICTE-Edunet)",
            "company": "Edunet Foundation (IBM & Microsoft Track)",
            "portal": "AICTE National Internship Portal",
            "location": "Remote / Pan-India",
            "stipend": "₹10,000 – ₹15,000/mo + Verified Certificate",
            "duration": "2 Months",
            "skills": ["Python", "AI / Cloud", "Git"],
            "mode": "Remote",
            "apply_url": "https://internship.aicte-india.org/",
        },
        {
            "title": "Cyber Defence & Signals Analytics Tech Intern",
            "company": "Indian Army Tech & Cyber Cadre (MoD)",
            "portal": "AICTE National Internship Portal",
            "location": "New Delhi / Hybrid",
            "stipend": "Govt Stipend + MoD Credential",
            "duration": "3 Months",
            "skills": ["Cybersecurity", "Python", "Networking"],
            "mode": "Hybrid",
            "apply_url": "https://internship.aicte-india.org/",
        },
        {
            "title": "Full Stack Web & Backend Engineering Intern",
            "company": "Unstop Verified Tech Startups",
            "portal": "Unstop",
            "location": "Bengaluru / Remote",
            "stipend": "₹15,000 – ₹25,000/mo",
            "duration": "3–6 Months",
            "skills": ["Python", "React.js", "REST APIs", "SQL"],
            "mode": "Remote",
            "apply_url": "https://unstop.com/internships",
        },
        {
            "title": "Software Engineering & Data Science Winter/Spring Intern",
            "company": "Internshala Verified Engineering Partners",
            "portal": "Internshala",
            "location": "Remote / Bengaluru / Pune",
            "stipend": "₹12,000 – ₹22,000/mo",
            "duration": "2–3 Months",
            "skills": ["Python", "JavaScript", "Data Structures"],
            "mode": "Remote",
            "apply_url": "https://internshala.com/internships/computer-science-internship/",
        },
        {
            "title": "Networking & Cloud Security Lab Intern",
            "company": "Cisco Networking Academy x AICTE",
            "portal": "AICTE Portal",
            "location": "Remote / Pan-India",
            "stipend": "Certification + Stipend Eligible",
            "duration": "8 Weeks",
            "skills": ["Computer Networks", "Linux", "Cybersecurity"],
            "mode": "Remote",
            "apply_url": "https://internship.aicte-india.org/",
        },
        {
            "title": "PM Internship Scheme — IT & Software Trainee",
            "company": "Top 500 Partner Companies (MCA Portal)",
            "portal": "PM Internship Portal",
            "location": "Pan-India",
            "stipend": "₹5,000/mo + ₹6,000 One-Time Grant",
            "duration": "12 Months",
            "skills": ["Python", "HTML", "SQL", "Excel"],
            "mode": "In-Office",
            "apply_url": "https://pminternship.mca.gov.in/",
        },
    ],
    "non_tech": [
        {
            "title": "Product Management & Growth Strategy Intern",
            "company": "Unstop Corporate & Consulting Track",
            "portal": "Unstop",
            "location": "Mumbai / Bengaluru / Remote",
            "stipend": "₹10,000 – ₹18,000/mo",
            "duration": "2–3 Months",
            "skills": ["Product Analytics", "Market Research", "Excel"],
            "mode": "Remote",
            "apply_url": "https://unstop.com/internships",
        },
        {
            "title": "Digital Marketing, SEO & Content Operations Intern",
            "company": "Internshala Verified Media & SaaS Firms",
            "portal": "Internshala",
            "location": "Work From Home",
            "stipend": "₹7,000 – ₹14,000/mo",
            "duration": "2 Months",
            "skills": ["SEO", "Content Strategy", "Social Media"],
            "mode": "Remote",
            "apply_url": "https://internshala.com/internships/marketing-internship/",
        },
        {
            "title": "Urban Governance & Smart City Operations Intern (TULIP)",
            "company": "Ministry of Housing & Urban Affairs (MoHUA)",
            "portal": "AICTE / TULIP Portal",
            "location": "Smart City SPVs across India",
            "stipend": "₹8,000 – ₹12,000/mo",
            "duration": "3–6 Months",
            "skills": ["Project Management", "Operations", "Reporting"],
            "mode": "In-Office",
            "apply_url": "https://internship.aicte-india.org/",
        },
        {
            "title": "Business Development & Campus Outreach Intern",
            "company": "Naukri Campus / Early-Stage Startups",
            "portal": "Naukri Campus",
            "location": "Remote / Hybrid",
            "stipend": "₹8,000 – ₹15,000/mo + Incentives",
            "duration": "2 Months",
            "skills": ["Communication", "CRM", "Negotiation"],
            "mode": "Remote",
            "apply_url": "https://www.naukri.com/internship-jobs",
        },
    ],
}


@app.route("/api/internships", methods=["GET"])
def get_internships():
    query = request.args.get("q", "").strip().lower()
    mode_filter = request.args.get("mode", "all").strip().lower()
    force_refresh = request.args.get("live", "true").lower() == "true"

    now_ts = time.time()
    today_str = datetime.now().strftime("%d %B %Y")
    current_month = datetime.now().strftime("%B %Y")

    cache_expired = (now_ts - INTERNSHIP_CACHE["timestamp"]) > CACHE_TTL_SECONDS
    data = INTERNSHIP_CACHE["data"] or DEFAULT_INTERNSHIPS
    source_tag = f"Auto-Updated Live ({current_month})"

    if force_refresh and (cache_expired or query or INTERNSHIP_CACHE["data"] is None):
        ai_interns = call_gemini_json(
            f"""Today's date is {today_str}. Search for currently active internships in India ({current_month}) across Internshala, Unstop, AICTE National Internship Portal, LinkedIn, and PM Internship Scheme.
            User query filter: '{query or "software, AI, data, product, marketing"}'.
            Return a JSON object with two keys:
            'tech' (list of 6 active tech/engineering internships) and
            'non_tech' (list of 4 active non-tech internships like product, marketing, operations, business).
            Each item MUST have keys: 'title', 'company', 'portal', 'location', 'stipend', 'duration', 'skills' (list of 3 strings), 'mode' ('Remote', 'In-Office', or 'Hybrid'), and 'apply_url' (valid official portal URL).""",
            use_search=True,
        )
        if ai_interns and isinstance(ai_interns, dict) and isinstance(ai_interns.get("tech"), list):
            data = {
                "tech": ai_interns.get("tech", DEFAULT_INTERNSHIPS["tech"]),
                "non_tech": ai_interns.get("non_tech", DEFAULT_INTERNSHIPS["non_tech"]),
            }
            if not query:
                INTERNSHIP_CACHE["data"] = data
                INTERNSHIP_CACHE["timestamp"] = now_ts
            source_tag = f"Live Google Search ({today_str})"
        elif INTERNSHIP_CACHE["data"] is None:
            source_tag = f"Fallback Directory (Check portals directly as of {today_str})"

    def filter_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out = []
        for item in items:
            if mode_filter != "all" and mode_filter not in item.get("mode", "").lower():
                continue
            if query:
                blob = f"{item.get('title', '')} {item.get('company', '')} {' '.join(item.get('skills', []))} {item.get('portal', '')}".lower()
                if query not in blob:
                    continue
            out.append(item)
        return out

    return jsonify({
        "source": source_tag,
        "updated_on": today_str,
        "tech": filter_items(data.get("tech", [])),
        "non_tech": filter_items(data.get("non_tech", [])),
    })


# ==============================================================================
# 10. SCHOLARSHIP FINDER (Auto-Updated with Real Date + 6-Hour Cache)
# ==============================================================================

DEFAULT_SCHOLARSHIPS = {
    "open": [
        {
            "name": "AICTE Pragati, Saksham & Swanath Technical Scholarships",
            "provider": "AICTE / National Scholarship Portal (Government)",
            "type": "Government",
            "amount": "₹50,000 / year for up to 4 years (₹2,00,000 total)",
            "eligibility": "1st/2nd-year B.Tech girls (Pragati), PwD ≥40% (Saksham), or wards of martyrs/orphans (Swanath); family income ≤ ₹8L",
            "deadline": "31 December 2026 (AY 2026–27; Institute verification till 15 Jan 2027, DNO/SNO/MNO till 31 Jan 2027)",
            "apply_url": "https://scholarships.gov.in/",
        },
        {
            "name": "Foundation for Excellence (FFE) B.E./B.Tech Scholarship",
            "provider": "Foundation for Excellence (Private / NGO)",
            "type": "Private",
            "amount": "₹50,000 / year (₹2,00,000 over 4 years) + Coding/English Bootcamps",
            "eligibility": "B.E./B.Tech (CSE, IT, ECE, EE, ME) students with ≥70% in Class 12 & family income ≤ ₹3,00,000/yr",
            "deadline": "31 December 2026 (2026–27 Cycle Active)",
            "apply_url": "https://ffe.org/scholarships/",
        },
        {
            "name": "Tata Trusts Means Grant for Professional / Engineering Colleges",
            "provider": "Tata Trusts (Private)",
            "type": "Private",
            "amount": "Up to 50%–80% Tuition Fee Grant",
            "eligibility": "Undergraduate B.Tech / Engineering students enrolled in recognized Indian institutions (Need-cum-Merit)",
            "deadline": "Open Rolling Window (2026–27 Academic Session)",
            "apply_url": "https://www.tatatrusts.org/our-work/individual-grants-programme/education-grants",
        },
        {
            "name": "HDFC Bank Parivartan's ECSS Programme (Merit-cum-Means)",
            "provider": "HDFC Bank / Buddy4Study (Private)",
            "type": "Private",
            "amount": "₹50,000 / year for B.Tech / Professional UG",
            "eligibility": "B.Tech students with ≥55% marks in previous exam & family income ≤ ₹2,50,000/yr",
            "deadline": "Extended Cycle Active (Check Buddy4Study Portal)",
            "apply_url": "https://www.buddy4study.com/page/hdfc-bank-parivartans-ecss-programme",
        },
        {
            "name": "TCS CodeVita Season 14 & NQT Merit Hiring/Fellowship Track",
            "provider": "Tata Consultancy Services (Private Exam-Based)",
            "type": "Private",
            "amount": "$10,000 Global Prize Pool + Direct Fast-Track Tech Offers & Stipends",
            "eligibility": "Engineering / CS / IT students graduating 2026–2029 across accredited institutes",
            "deadline": "Active 2026–27 Season Rounds",
            "apply_url": "https://codevita.tcsapps.com/",
        },
        {
            "name": "State Post-Matric & Merit-cum-Means Technical Scholarships (NSP / State Portals)",
            "provider": "Ministry of Social Justice / State Govts (Government)",
            "type": "Government",
            "amount": "₹15,000 – ₹60,000 / year (Tuition + Maintenance Allowance)",
            "eligibility": "SC / ST / OBC / EWS / Minority B.Tech students meeting state domicile & income criteria",
            "deadline": "31 December 2026 – 15 January 2027 (State-wise deadlines)",
            "apply_url": "https://scholarships.gov.in/",
        },
    ],
    "upcoming": [
        {
            "name": "Microsoft Research India Research Fellows Program",
            "provider": "Microsoft Research India (Private Fellowship)",
            "type": "Private",
            "amount": "Competitive Stipend + 1–2 Year Paid Research Fellowship at Bengaluru Lab",
            "eligibility": "Final-year B.Tech / B.E. / M.Tech CS/AI students graduating by Summer 2027",
            "last_year_release": "7 January 2026 (Closed 15 February 2026)",
            "expected_window": "January 2027 (Opens 1st–2nd Week of January)",
            "apply_url": "https://www.microsoft.com/en-us/research/academic-program/research-fellows-program-at-microsoft-research-india/",
        },
        {
            "name": "Generation Google Scholarship (Women in Computer Science — APAC)",
            "provider": "Google (Private)",
            "type": "Private",
            "amount": "$2,500 USD (~₹2,10,000) Academic Grant",
            "eligibility": "Full-time 1st/2nd-year female undergraduate students in Computer Science / Tech in India/APAC",
            "last_year_release": "July 2026 (Closed mid-August 2026)",
            "expected_window": "July – August 2027 (Annual Cycle)",
            "apply_url": "https://buildyourfuture.withgoogle.com/scholarships/generation-google-scholarship-apac",
        },
        {
            "name": "Google PhD & Research Fellowship India",
            "provider": "Google Research (Private)",
            "type": "Private",
            "amount": "Full Tuition + Multi-Year Research Stipend + Google Mentor",
            "eligibility": "Outstanding CS / AI researchers nominated through Indian universities",
            "last_year_release": "5 March 2026 (Closed 30 April 2026)",
            "expected_window": "March – April 2027 (Annual Cycle)",
            "apply_url": "https://research.google/programs-and-collaborations/phd-fellowship/",
        },
        {
            "name": "PM-USP Central Sector Scheme of Scholarships (CSSS)",
            "provider": "Ministry of Education, Govt of India (Government)",
            "type": "Government",
            "amount": "₹12,000/yr (Years 1–3) + ₹20,000 in 4th Year (₹56,000 total)",
            "eligibility": "Top 20th percentile in Class 12 Board pursuing regular B.Tech; family income ≤ ₹4.5L/yr",
            "last_year_release": "1 June 2026 (Closed November 2026 on NSP)",
            "expected_window": "June – October 2027 (NSP Portal)",
            "apply_url": "https://scholarships.gov.in/",
        },
        {
            "name": "Reliance Foundation Undergraduate Scholarship (Aptitude Exam-Based)",
            "provider": "Reliance Foundation (Private)",
            "type": "Private",
            "amount": "Up to ₹2,00,000 over degree duration (5,000 scholars nationwide)",
            "eligibility": "1st-year UG students across streams (including B.Tech) with ≥60% in Class 12 & online aptitude test",
            "last_year_release": "14 August 2026 (Closed 5 October 2026)",
            "expected_window": "August – October 2027 (Annual Cycle)",
            "apply_url": "https://www.scholarships.reliancefoundation.org/",
        },
        {
            "name": "Siemens Scholarship Program for Engineering Students",
            "provider": "Siemens India (Private)",
            "type": "Private",
            "amount": "100% Tuition Reimbursement + Laptop/Book Allowance + Paid Internships",
            "eligibility": "1st-year B.Tech (CSE/IT/ECE/EE/ME) in Govt Engineering Colleges; family income ≤ ₹2L/yr",
            "last_year_release": "August 2026 (Closed October 2026)",
            "expected_window": "August – October 2027 (Annual Cycle)",
            "apply_url": "https://www.siemens.com/in/en/company/sustainability/corporate-citizenship/siemens-scholarship-program.html",
        },
        {
            "name": "Infosys Foundation STEM Stars Scholarship",
            "provider": "Infosys Foundation (Private)",
            "type": "Private",
            "amount": "Up to ₹1,00,000 / year covering tuition, living & study materials",
            "eligibility": "Female students enrolled in 1st-year STEM / B.Tech programs at NIRF-accredited colleges; income ≤ ₹8L/yr",
            "last_year_release": "August 2026 (Closed September 2026)",
            "expected_window": "August – September 2027 (Annual Cycle)",
            "apply_url": "https://www.infosys.org/infosys-foundation/initiatives/stem-stars-scholarship.html",
        },
    ],
}


@app.route("/api/scholarships", methods=["GET"])
def get_scholarships():
    category = request.args.get("category", "all").strip().lower()
    force_refresh = request.args.get("live", "true").lower() == "true"

    now_ts = time.time()
    today_str = datetime.now().strftime("%d %B %Y")
    current_year = datetime.now().year
    cache_expired = (now_ts - SCHOLARSHIP_CACHE["timestamp"]) > CACHE_TTL_SECONDS

    data = SCHOLARSHIP_CACHE["data"] or DEFAULT_SCHOLARSHIPS
    source_tag = f"Auto-Updated Live ({today_str})"

    if force_refresh and (cache_expired or SCHOLARSHIP_CACHE["data"] is None):
        ai_sch = call_gemini_json(
            f"""Today's date is {today_str}. Search for official Indian Government and Private scholarships, fellowships, and exam-based programs for B.Tech / Computer Science / Engineering students currently active or upcoming relative to {today_str} (including NSP, AICTE Pragati/Saksham/Swanath, Microsoft, Google, TCS, Reliance, FFE, HDFC, Infosys).
            Verify actual current open/closed status as of {today_str}—do NOT mark closed schemes as open.
            Return a JSON object with two keys:
            1. 'open': list of 5 scholarships currently open on {today_str}, each with keys: 'name', 'provider', 'type' ('Government' or 'Private'), 'amount', 'eligibility', 'deadline', 'apply_url'.
            2. 'upcoming': list of 6 major annual scholarships currently closed on {today_str}, each with keys: 'name', 'provider', 'type' ('Government' or 'Private'), 'amount', 'eligibility', 'last_year_release' (when released in {current_year - 1} or {current_year}), 'expected_window' (official announced date or expected window ahead of {today_str}), 'apply_url'.""",
            use_search=True,
        )
        if (
            ai_sch
            and isinstance(ai_sch, dict)
            and isinstance(ai_sch.get("open"), list)
            and isinstance(ai_sch.get("upcoming"), list)
        ):
            data = ai_sch
            SCHOLARSHIP_CACHE["data"] = data
            SCHOLARSHIP_CACHE["timestamp"] = now_ts
            source_tag = f"Live Google Search ({today_str})"
        elif SCHOLARSHIP_CACHE["data"] is None:
            source_tag = f"Fallback Directory (Verify official dates as of {today_str})"

    def filter_type(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if category == "all":
            return items
        return [i for i in items if category in i.get("type", "").lower()]

    return jsonify({
        "source": source_tag,
        "updated_on": today_str,
        "open": filter_type(data.get("open", [])),
        "upcoming": filter_type(data.get("upcoming", [])),
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)