const TITLES = {
    "resume-analyzer": ["1. AI Resume Analyzer", "Upload your PDF/TXT resume or paste text for an accurate multi-factor ATS compatibility score."],
    "career-rec": ["2. AI Career Match", "High-scope market leaders and all career paths aligned with your technical profile."],
    "skill-gap": ["3. Smart Skill Gap Analyzer", "Compare your current skills against target roles and prioritize missing core competencies."],
    "roadmap": ["4. AI Learning Roadmap", "Structured step-by-step milestones, tools to master, and hands-on deliverables."],
    "projects": ["5. Personalized Project Ideas", "Resume-worthy projects strictly tailored to your extracted resume tech stack."],
    "coding-test": ["6. Coding Assessment", "Solve real DSA problems evaluated in a sandboxed unit-test runner to unlock Verified Coder."],
    "mock-interview": ["7. AI Mock Interview", "Continuous adaptive interview loop scaling from Easy → Medium → Hard based on your answers."],
    "chatbot": ["8. Sarathi AI Career Chatbot", "24/7 profile-aware career mentorship in Hinglish and English."],
    "internships": ["9. Live Internship Finder", "Active Tech (Priority) and Non-Tech internships across major portals with direct apply links."],
    "scholarships": ["10. Scholarship Finder", "Government and private tech scholarships separated into Currently Open and Annual Upcoming cycles."],
    "resume-builder": ["11. ATS Resume Builder", "Generate and print a clean, single-column ATS-friendly resume with all essential sections."]
};

let CODING_PROBLEMS_CACHE = [];

// Navigation Switcher (Modules 1 to 11)
function openModule(id, btn) {
    document.querySelectorAll('.module-section').forEach(sec => sec.classList.remove('active'));
    document.getElementById(id).classList.add('active');

    document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
    if (btn) btn.classList.add('active');

    document.getElementById('page-title').innerText = TITLES[id][0];
    document.getElementById('page-subtitle').innerText = TITLES[id][1];

    if (id === 'career-rec') loadCareerMatch();
    if (id === 'skill-gap') loadSkillGap();
    if (id === 'roadmap') loadRoadmap();
    if (id === 'projects') loadProjects();
    if (id === 'coding-test') loadCodingProblems();
    if (id === 'internships') loadInternships(true);
    if (id === 'scholarships') loadScholarships(true);
    if (id === 'resume-builder') updateResumePreview();
}

// 1. AI Resume Analyzer
async function analyzeResume() {
    const fileInput = document.getElementById('resume-file');
    const textInput = document.getElementById('resume-text-input').value.trim();
    const roleSelect = document.getElementById('resume-role-select').value;
    const errEl = document.getElementById('resume-error');
    errEl.classList.add('hidden');

    const formData = new FormData();
    if (fileInput.files.length > 0) {
        formData.append('resume', fileInput.files[0]);
    }
    if (textInput) {
        formData.append('resume_text', textInput);
    }
    formData.append('target_role', roleSelect);

    const res = await fetch('/api/analyze-resume', { method: 'POST', body: formData });
    const data = await res.json();

    if (!res.ok) {
        errEl.innerText = data.error || "Failed to analyze resume.";
        errEl.classList.remove('hidden');
        return;
    }

    document.getElementById('resume-result').classList.remove('hidden');
    document.getElementById('ats-score').innerText = data.ats_score + '%';
    document.getElementById('ats-rating').innerText = data.rating;
    document.getElementById('resume-summary').innerText = data.summary;

    const bd = data.breakdown;
    const bars = [
        ["Role Keywords", bd.keywords.score, bd.keywords.max, "bg-blue-600"],
        ["ATS Sections", bd.sections.score, bd.sections.max, "bg-indigo-600"],
        ["Impact & Metrics", bd.impact.score, bd.impact.max, "bg-emerald-600"],
        ["Format & Links", bd.formatting.score, bd.formatting.max, "bg-purple-600"]
    ];
    document.getElementById('ats-breakdown').innerHTML = bars.map(([label, val, max, color]) => `
        <div class="bg-slate-50 p-2.5 rounded-lg border border-slate-100">
            <div class="flex justify-between font-semibold mb-1">
                <span>${label}</span><span>${val}/${max}</span>
            </div>
            <div class="w-full bg-slate-200 h-1.5 rounded-full overflow-hidden">
                <div class="${color} h-full" style="width:${Math.round((val / max) * 100)}%"></div>
            </div>
        </div>
    `).join('');

    document.getElementById('extracted-skills').innerHTML = data.found_skills.length
        ? data.found_skills.map(s => `<span class="px-2.5 py-1 bg-blue-100 text-blue-800 rounded-full text-xs font-semibold">${s}</span>`).join('')
        : `<span class="text-xs text-slate-400">No standard tech keywords detected.</span>`;

    document.getElementById('resume-strengths').innerHTML = data.strengths.map(s => `<li>${s}</li>`).join('');
    document.getElementById('resume-improvements').innerHTML = data.improvements.map(s => `<li>${s}</li>`).join('');
    document.getElementById('header-skills-count').innerText = `${data.found_skills.length} Active Skills`;
}

// 2. AI Career Match (High-Scope Section + All Career Options)
async function loadCareerMatch() {
    const res = await fetch('/api/career-match');
    const data = await res.json();

    document.getElementById('high-scope-careers').innerHTML = data.high_scope_careers.map(c => `
        <div class="bg-white/10 backdrop-blur border border-white/15 p-5 rounded-xl flex flex-col justify-between">
            <div>
                <div class="flex justify-between items-center gap-2">
                    <span class="text-[11px] font-bold bg-amber-400/20 text-amber-300 px-2.5 py-0.5 rounded-full">${c.demand_tag}</span>
                    <span class="text-xs font-extrabold text-emerald-300">${c.match_percent}% Profile Match</span>
                </div>
                <h4 class="text-lg font-bold mt-2">${c.title}</h4>
                <p class="text-xs text-blue-100 mt-1">${c.growth}</p>
                <p class="text-xs text-amber-200 font-semibold mt-2">Avg Package: ${c.salary}</p>
            </div>
            <div class="mt-3 pt-3 border-t border-white/10 flex items-center justify-between">
                <span class="text-[11px] text-slate-300">Next: ${c.next_skills.join(', ') || 'Interview Ready'}</span>
                <button onclick="selectRoleForGap('${c.title}')" class="text-xs bg-white text-slate-900 px-3 py-1 rounded-lg font-bold hover:bg-amber-300 transition">
                    Check Gap →
                </button>
            </div>
        </div>
    `).join('');

    document.getElementById('all-career-cards').innerHTML = data.all_careers.map(c => `
        <div class="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm flex flex-col justify-between">
            <div>
                <div class="flex justify-between items-center">
                    <span class="text-xs font-bold text-indigo-600 bg-indigo-50 px-2.5 py-1 rounded-full">${c.match_percent}% Match</span>
                    <span class="text-[11px] font-semibold text-slate-500">${c.salary}</span>
                </div>
                <h4 class="text-base font-bold mt-3 text-slate-900">${c.title}</h4>
                <p class="text-xs text-slate-500 mt-1">${c.growth}</p>
                <div class="mt-3 flex flex-wrap gap-1">
                    ${c.matched_skills.map(s => `<span class="text-[11px] bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded">${s}</span>`).join('')}
                </div>
            </div>
            <button onclick="selectRoleForGap('${c.title}')" class="mt-4 w-full bg-slate-900 text-white py-2 rounded-xl text-xs font-semibold hover:bg-indigo-600 transition">
                Analyze Skill Gap
            </button>
        </div>
    `).join('');
}

function selectRoleForGap(role) {
    const sel = document.getElementById('target-role-select');
    if ([...sel.options].some(o => o.value === role)) {
        sel.value = role;
    }
    const navBtn = document.querySelectorAll('.nav-btn')[2];
    openModule('skill-gap', navBtn);
}

// 3. Smart Skill Gap Analyzer
async function loadSkillGap(customRole = null) {
    const role = customRole || document.getElementById('target-role-select').value;
    const res = await fetch(`/api/skill-gap?role=${encodeURIComponent(role)}`);
    const data = await res.json();

    document.getElementById('gap-percent').innerText = data.match_percent + '%';
    document.getElementById('have-skills').innerHTML = data.user_skills.length
        ? data.user_skills.map(s => `<span class="px-3 py-1 bg-emerald-100 text-emerald-800 rounded-full text-xs font-semibold">${s}</span>`).join('')
        : `<span class="text-xs text-slate-400">Upload resume first</span>`;

    document.getElementById('missing-core-skills').innerHTML = data.missing_core.length
        ? data.missing_core.map(s => `<span class="px-3 py-1 bg-rose-100 text-rose-800 rounded-full text-xs font-semibold">${s}</span>`).join('')
        : `<span class="text-xs font-semibold text-emerald-700">All core skills matched!</span>`;

    document.getElementById('missing-bonus-skills').innerHTML = data.missing_bonus.length
        ? data.missing_bonus.map(s => `<span class="px-3 py-1 bg-amber-100 text-amber-800 rounded-full text-xs font-semibold">${s}</span>`).join('')
        : `<span class="text-xs font-semibold text-emerald-700">All bonus skills matched!</span>`;
}

function applyCustomRole() {
    const custom = document.getElementById('custom-role-input').value.trim();
    if (custom) loadSkillGap(custom);
}

// 4. AI Learning Roadmap
async function loadRoadmap() {
    const role = document.getElementById('target-role-select').value;
    const duration = document.getElementById('roadmap-duration').value;
    document.getElementById('roadmap-role-title').innerText = `${role} (${duration})`;

    const res = await fetch(`/api/roadmap?role=${encodeURIComponent(role)}&duration=${encodeURIComponent(duration)}`);
    const data = await res.json();

    document.getElementById('roadmap-list').innerHTML = data.roadmap.map(r => `
        <div class="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-3">
                    <span class="bg-purple-100 text-purple-800 font-bold text-xs px-3 py-1 rounded-lg">${r.phase}</span>
                    <h4 class="font-bold text-base text-slate-900">${r.milestone}</h4>
                </div>
                <div class="flex flex-wrap gap-1.5">
                    ${(r.tools_to_learn || []).map(t => `<span class="text-[11px] bg-slate-100 text-slate-700 px-2.5 py-0.5 rounded font-medium">${t}</span>`).join('')}
                </div>
            </div>
            <ul class="list-disc pl-5 text-xs text-slate-600 space-y-1.5">
                ${(r.action_steps || []).map(step => `<li>${step}</li>`).join('')}
            </ul>
            <div class="bg-emerald-50 border border-emerald-100 px-3.5 py-2 rounded-xl text-xs text-emerald-800 font-semibold">
                <i class="fa-solid fa-flag-checkered mr-1.5"></i>Milestone Deliverable: ${r.deliverable}
            </div>
        </div>
    `).join('');
}

// 5. Personalized Project Ideas
async function loadProjects() {
    const res = await fetch('/api/projects');
    const data = await res.json();

    document.getElementById('project-stack-banner').innerText = data.user_skills.join(', ');
    document.getElementById('project-list').innerHTML = data.projects.map(p => `
        <div class="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm flex flex-col justify-between space-y-4">
            <div>
                <div class="flex justify-between items-center">
                    <span class="text-xs font-bold text-cyan-800 bg-cyan-50 px-2.5 py-1 rounded-full">${p.difficulty}</span>
                    <span class="text-[11px] font-semibold text-purple-700 bg-purple-50 px-2.5 py-0.5 rounded-full">+ Stretch: ${p.stretch_skill}</span>
                </div>
                <h4 class="font-bold text-base mt-3 text-slate-900">${p.title}</h4>
                <p class="text-xs text-slate-600 mt-2 leading-relaxed">${p.description}</p>
                <div class="mt-3 flex flex-wrap gap-1.5">
                    ${(p.resume_skills_used || []).map(s => `<span class="text-[11px] bg-blue-50 text-blue-700 px-2 py-0.5 rounded font-semibold">${s}</span>`).join('')}
                </div>
            </div>
            <div class="bg-slate-50 p-3 rounded-xl border border-slate-100">
                <span class="text-[10px] font-bold uppercase text-slate-400 block">Resume Bullet Point</span>
                <p class="text-xs text-slate-700 mt-0.5 italic">"${p.resume_bullet}"</p>
            </div>
        </div>
    `).join('');
}

// 6. Coding Assessment
async function loadCodingProblems() {
    const res = await fetch('/api/coding/problems');
    const data = await res.json();
    CODING_PROBLEMS_CACHE = data.problems;

    const select = document.getElementById('coding-problem-select');
    if (select.options.length === 0) {
        select.innerHTML = CODING_PROBLEMS_CACHE.map(p => `<option value="${p.id}">${p.title} (${p.difficulty})</option>`).join('');
    }
    selectCodingProblem();
}

function selectCodingProblem() {
    const id = document.getElementById('coding-problem-select').value;
    const prob = CODING_PROBLEMS_CACHE.find(p => p.id === id) || CODING_PROBLEMS_CACHE[0];
    if (!prob) return;

    document.getElementById('problem-title').innerText = prob.title;
    document.getElementById('problem-difficulty').innerText = prob.difficulty;
    document.getElementById('problem-desc').innerText = prob.description;
    document.getElementById('problem-examples').innerText = prob.examples;
    document.getElementById('code-editor').value = prob.starter_code;
    document.getElementById('code-result').innerText = '';
    document.getElementById('test-cases-output').innerHTML = '';
}

function resetProblemCode() {
    selectCodingProblem();
}

async function runCodeTest() {
    const problem_id = document.getElementById('coding-problem-select').value;
    const code = document.getElementById('code-editor').value;

    const res = await fetch('/api/coding/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ problem_id, code })
    });
    const data = await res.json();

    const resEl = document.getElementById('code-result');
    resEl.innerText = data.message;
    resEl.className = data.passed ? "text-sm font-bold text-emerald-600" : "text-sm font-bold text-rose-600";

    document.getElementById('test-cases-output').innerHTML = (data.test_results || []).map(tc => `
        <div class="p-3 rounded-xl border text-xs flex flex-wrap justify-between items-center gap-2 ${tc.passed ? 'bg-emerald-50/60 border-emerald-200 text-emerald-900' : 'bg-rose-50/60 border-rose-200 text-rose-900'}">
            <span class="font-bold">${tc.passed ? '✓' : '✗'} Case #${tc.case}</span>
            <span class="font-mono">Input: ${tc.input}</span>
            <span class="font-mono">Expected: ${tc.expected}</span>
            <span class="font-mono">Got: ${tc.actual}</span>
        </div>
    `).join('');

    if (data.passed) {
        const badge = document.getElementById('badge-status');
        badge.innerText = "✓ Verified Coder";
        badge.className = "text-xs px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-bold";
    }
}

// 7. AI Mock Interview (Continuous Adaptive Loop)
async function startMockInterview() {
    const role = document.getElementById('int-role-select').value;
    const res = await fetch('/api/mock-interview/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role })
    });
    const data = await res.json();

    document.getElementById('interview-final-report').classList.add('hidden');
    document.getElementById('interview-feedback').classList.add('hidden');
    document.getElementById('int-question-num').innerText = `Question #${data.question_num}`;
    document.getElementById('int-difficulty-badge').innerText = `Difficulty: ${data.difficulty}`;
    document.getElementById('int-question-text').innerText = data.question;
    document.getElementById('interview-answer').value = '';
}

async function submitInterviewAnswer() {
    const answerEl = document.getElementById('interview-answer');
    const answer = answerEl.value.trim();
    if (!answer) return;

    const btn = document.getElementById('submit-int-btn');
    btn.disabled = true;
    btn.innerText = "Evaluating & Generating Next Question...";

    const res = await fetch('/api/mock-interview/answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answer })
    });
    const data = await res.json();

    btn.disabled = false;
    btn.innerText = "Submit Answer & Next Question →";

    document.getElementById('interview-feedback').classList.remove('hidden');
    document.getElementById('int-score').innerText = data.score + '/100';
    document.getElementById('int-tips').innerText = data.feedback;
    document.getElementById('int-english').innerText = `"${data.corporate_english}"`;

    // Load next adaptive question seamlessly
    document.getElementById('int-question-num').innerText = `Question #${data.next_question_num}`;
    document.getElementById('int-difficulty-badge').innerText = `Difficulty: ${data.next_difficulty}`;
    document.getElementById('int-question-text').innerText = data.next_question;
    answerEl.value = '';
}

async function endMockInterview() {
    const res = await fetch('/api/mock-interview/end', { method: 'POST' });
    const data = await res.json();

    document.getElementById('interview-final-report').classList.remove('hidden');
    document.getElementById('int-final-summary').innerText = data.summary;
    document.getElementById('int-final-count').innerText = data.total_questions;
    document.getElementById('int-final-avg').innerText = data.average_score + '/100';
    document.getElementById('int-final-diff').innerText = data.highest_difficulty;
}

// 8. Sarathi AI Chatbot
async function sendChat() {
    const input = document.getElementById('chat-input');
    const text = input.value.trim();
    if (!text) return;

    const box = document.getElementById('chat-box');
    box.innerHTML += `<div class="bg-blue-600 text-white p-3.5 rounded-2xl rounded-tr-none text-sm max-w-md ml-auto">${text}</div>`;
    input.value = '';

    const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text })
    });
    const data = await res.json();
    box.innerHTML += `<div class="bg-white p-3.5 rounded-2xl rounded-tl-none border border-slate-200 text-sm max-w-lg shadow-sm">${data.reply}</div>`;
    box.scrollTop = box.scrollHeight;
}

// 9. Live Internship Finder (Tech Priority + Non-Tech)
async function loadInternships(live = true) {
    const q = document.getElementById('intern-search').value.trim();
    const mode = document.getElementById('intern-mode').value;
    document.getElementById('intern-source-badge').innerText = live ? "Searching live portals..." : "Loading listings...";

    const res = await fetch(`/api/internships?q=${encodeURIComponent(q)}&mode=${encodeURIComponent(mode)}&live=${live}`);
    const data = await res.json();
    document.getElementById('intern-source-badge').innerText = data.source;

    const renderCard = (i, isTech) => `
        <div class="bg-white p-5 rounded-2xl border ${isTech ? 'border-blue-200' : 'border-slate-200'} shadow-sm flex flex-col justify-between">
            <div>
                <div class="flex justify-between items-center gap-2">
                    <span class="text-[11px] font-bold ${isTech ? 'text-blue-700 bg-blue-50' : 'text-slate-700 bg-slate-100'} px-2.5 py-0.5 rounded-full">${i.portal}</span>
                    <span class="text-xs font-bold text-emerald-700">${i.stipend}</span>
                </div>
                <h4 class="font-bold text-base mt-2.5 text-slate-900">${i.title}</h4>
                <p class="text-xs text-slate-500 mt-0.5">${i.company} • ${i.location} • ${i.duration}</p>
                <div class="mt-3 flex flex-wrap gap-1.5">
                    ${(i.skills || []).map(s => `<span class="text-[11px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded">${s}</span>`).join('')}
                </div>
            </div>
            <div class="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
                <a href="${i.apply_url}" target="_blank" rel="noopener noreferrer" class="text-xs text-blue-600 hover:underline truncate max-w-[180px]">
                    ${i.apply_url.replace('https://', '')}
                </a>
                <a href="${i.apply_url}" target="_blank" rel="noopener noreferrer" class="bg-slate-900 text-white px-4 py-2 rounded-xl text-xs font-semibold hover:bg-blue-600 transition shrink-0">
                    Apply on Portal <i class="fa-solid fa-arrow-up-right-from-square ml-1"></i>
                </a>
            </div>
        </div>
    `;

    document.getElementById('tech-internship-list').innerHTML = data.tech.length
        ? data.tech.map(i => renderCard(i, true)).join('')
        : `<p class="text-xs text-slate-500">No matching tech internships found for this filter.</p>`;

    document.getElementById('nontech-internship-list').innerHTML = data.non_tech.length
        ? data.non_tech.map(i => renderCard(i, false)).join('')
        : `<p class="text-xs text-slate-500">No matching non-tech internships found for this filter.</p>`;
}

// 10. Scholarship Finder (Currently Open vs Upcoming/Annual)
async function loadScholarships(live = true) {
    const category = document.getElementById('scholarship-category').value;
    document.getElementById('scholarship-source-badge').innerText = live ? "Checking live scholarship portals..." : "";

    const res = await fetch(`/api/scholarships?category=${encodeURIComponent(category)}&live=${live}`);
    const data = await res.json();
    document.getElementById('scholarship-source-badge').innerText = data.source;

    document.getElementById('open-scholarship-list').innerHTML = data.open.map(s => `
        <div class="bg-white p-5 rounded-2xl border border-emerald-200 shadow-sm flex flex-col justify-between">
            <div>
                <div class="flex justify-between items-center gap-2">
                    <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-full ${s.type === 'Government' ? 'bg-orange-100 text-orange-800' : 'bg-indigo-100 text-indigo-800'}">${s.type}</span>
                    <span class="text-xs font-bold text-emerald-700">${s.amount}</span>
                </div>
                <h4 class="font-bold text-base mt-2.5 text-slate-900">${s.name}</h4>
                <p class="text-[11px] font-semibold text-slate-500">${s.provider}</p>
                <p class="text-xs text-slate-600 mt-2">${s.eligibility}</p>
            </div>
            <div class="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
                <span class="text-xs font-semibold text-rose-600">Deadline: ${s.deadline}</span>
                <a href="${s.apply_url}" target="_blank" rel="noopener noreferrer" class="bg-emerald-600 text-white px-4 py-2 rounded-xl text-xs font-semibold hover:bg-emerald-700 transition shrink-0">
                    Apply Now <i class="fa-solid fa-arrow-up-right-from-square ml-1"></i>
                </a>
            </div>
        </div>
    `).join('');

    document.getElementById('upcoming-scholarship-list').innerHTML = data.upcoming.map(s => `
        <div class="bg-white p-5 rounded-2xl border border-slate-200 shadow-sm flex flex-col justify-between">
            <div>
                <div class="flex justify-between items-center gap-2">
                    <span class="text-[11px] font-bold px-2.5 py-0.5 rounded-full ${s.type === 'Government' ? 'bg-orange-100 text-orange-800' : 'bg-indigo-100 text-indigo-800'}">${s.type}</span>
                    <span class="text-xs font-bold text-slate-700">${s.amount}</span>
                </div>
                <h4 class="font-bold text-base mt-2.5 text-slate-900">${s.name}</h4>
                <p class="text-[11px] font-semibold text-slate-500">${s.provider}</p>
                <p class="text-xs text-slate-600 mt-2">${s.eligibility}</p>
                <div class="mt-3 bg-amber-50/70 border border-amber-100 p-2.5 rounded-xl text-xs space-y-1">
                    <p class="text-slate-600"><span class="font-semibold">Last Cycle:</span> ${s.last_year_release}</p>
                    <p class="text-amber-900 font-bold"><span class="font-semibold">Expected Window:</span> ${s.expected_window}</p>
                </div>
            </div>
            <div class="mt-3 pt-2 flex justify-end">
                <a href="${s.apply_url}" target="_blank" rel="noopener noreferrer" class="text-xs font-semibold text-blue-600 hover:underline">
                    Official Portal & Details ↗
                </a>
            </div>
        </div>
    `).join('');
}

// 11. ATS Resume Builder
function updateResumePreview() {
    document.getElementById('prev-name').innerText = document.getElementById('rb-name').value;
    document.getElementById('prev-role').innerText = document.getElementById('rb-role').value;
    document.getElementById('prev-contact').innerText = document.getElementById('rb-contact').value;
    document.getElementById('prev-summary').innerText = document.getElementById('rb-summary').value;
    document.getElementById('prev-skills').innerText = document.getElementById('rb-skills').value;
    document.getElementById('prev-experience').innerText = document.getElementById('rb-experience').value;
    document.getElementById('prev-projects').innerText = document.getElementById('rb-projects').value;
    document.getElementById('prev-education').innerText = document.getElementById('rb-education').value;
    document.getElementById('prev-certs').innerText = document.getElementById('rb-certs').value;
}

async function syncProfileToBuilder() {
    const res = await fetch('/api/profile');
    const p = await res.json();
    document.getElementById('rb-role').value = p.target_role;
    document.getElementById('rb-skills').value = `Technical Skills: ${p.skills.join(', ')}`;
    if (p.verified_coding) {
        const certs = document.getElementById('rb-certs');
        if (!certs.value.includes('Verified Coder')) {
            certs.value += `\n• SkillBridge Verified Coder Assessment Badge (Score: ${p.coding_score}/100)`;
        }
    }
    updateResumePreview();
}

// Initialize Resume Preview on page load
document.addEventListener('DOMContentLoaded', () => {
    updateResumePreview();
});