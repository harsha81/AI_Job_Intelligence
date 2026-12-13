let appChart = null;
let cachedResumes = [];
let toastInstance = null;

const INITIAL_JOBS_VISIBLE = 20;
const FETCH_COOLDOWN_DAYS = 5;
const FETCH_COOLDOWN_MS = FETCH_COOLDOWN_DAYS * 24 * 60 * 60 * 1000;

let displayedJobs = [];
let displayedJobsRanked = false;
let visibleJobsLimit = INITIAL_JOBS_VISIBLE;
let serverCooldowns = { linkedin: null, naukri: null };

const PANE_TITLES = {
    "pane-overview": "Dashboard Overview",
    "pane-resumes": "Resumes & AI Optimizer",
    "pane-jobs": "Jobs & Compatibility Matching",
    "pane-interview": "Interview Preparation",
    "pane-applications": "Applications & Saved Jobs",
};

const getResumeId = () => document.getElementById("activeResumeSelect").value;

function esc(value) {
    const d = document.createElement("div");
    d.textContent = value ?? "";
    return d.innerHTML;
}

function showToast(message) {
    const el = document.getElementById("appToast");
    document.getElementById("appToastBody").textContent = message;
    if (!toastInstance) toastInstance = new bootstrap.Toast(el, { delay: 3200 });
    toastInstance.show();
}

async function api(url, options = {}) {
    const res = await fetch(url, options);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Request failed");
    return data;
}

function switchPane(paneId) {
    document.querySelectorAll(".section-pane").forEach((p) => p.classList.toggle("active", p.id === paneId));
    document.querySelectorAll(".sidebar .nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.pane === paneId));
    document.getElementById("pageHeading").textContent = PANE_TITLES[paneId] || "Dashboard";
}

function scoreColor(score) {
    if (score >= 70) return "success";
    if (score >= 45) return "warning";
    return "danger";
}

function sanitizeUiError(msg) {
    return String(msg || "Request failed").replace(/apify/gi, "job import service");
}

function safeApplyUrl(url) {
    const trimmed = String(url || "").trim();
    return /^https?:\/\//i.test(trimmed) ? trimmed : "";
}

function buildApplyLinkHtml(url, label = "Apply") {
    const validUrl = safeApplyUrl(url);
    if (!validUrl) return "";
    return `<a href="${esc(validUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-primary"><i class="bi bi-box-arrow-up-right me-1"></i>${esc(label)}</a>`;
}

function formatExperienceText(job) {
    const minExp = job?.min_experience_years;
    const maxExp = job?.max_experience_years;
    const expReq = job?.experience_required;
    if (minExp !== null && minExp !== undefined) {
        if (maxExp !== null && maxExp !== undefined) {
            return `Min Exp: ${minExp} yr(s) (${minExp}-${maxExp} yrs)`;
        }
        return `Minimum ${minExp} Year(s) Of Experience Required`;
    }
    if (expReq) return `Exp: ${expReq}`;
    return "Min Exp: Not specified";
}

function getLocalFetchTimestamp(provider) {
    try {
        const raw = localStorage.getItem(`careerIntel_lastFetch_${provider}`);
        const num = raw ? Number(raw) : 0;
        return Number.isFinite(num) && num > 0 ? num : 0;
    } catch {
        return 0;
    }
}

function setLocalFetchTimestamp(provider, timestampMs = Date.now()) {
    try {
        localStorage.setItem(`careerIntel_lastFetch_${provider}`, String(timestampMs));
    } catch {
        // Ignore storage errors in restricted contexts
    }
}

async function loadFetchCooldowns() {
    try {
        const data = await api("/jobs/fetch-cooldown");
        serverCooldowns = {
            linkedin: data.linkedin || null,
            naukri: data.naukri || null,
        };
    } catch {
        // Keep existing or localStorage fallback if cooldown endpoint is temporarily unavailable
    }
}

function getEffectiveCooldown(provider) {
    const srv = serverCooldowns[provider];
    const srvMs = srv && srv.last_fetched_at ? Date.parse(srv.last_fetched_at) : 0;
    const localMs = getLocalFetchTimestamp(provider);
    const lastFetchedMs = Math.max(Number.isFinite(srvMs) ? srvMs : 0, localMs);

    if (!lastFetchedMs) {
        return { inCooldown: false, remainingDays: 0, remainingMs: 0, lastFetchedMs: 0, endsAtMs: 0 };
    }

    const endsAtMs = lastFetchedMs + FETCH_COOLDOWN_MS;
    const remainingMs = Math.max(0, endsAtMs - Date.now());
    const inCooldown = remainingMs > 0;
    const remainingDays = inCooldown ? Math.max(1, Math.ceil(remainingMs / (24 * 60 * 60 * 1000))) : 0;
    return { inCooldown, remainingDays, remainingMs, lastFetchedMs, endsAtMs };
}

function showCooldownPopup(provider, cooldown) {
    const label = provider === "naukri" ? "Naukri" : "LinkedIn";
    const dayWord = cooldown.remainingDays === 1 ? "day" : "days";
    const lastDateStr = new Date(cooldown.lastFetchedMs).toLocaleString();
    const endDateStr = new Date(cooldown.endsAtMs).toLocaleString();

    document.getElementById("cooldownModalTitle").innerHTML =
        `<i class="bi bi-hourglass-split me-2 text-warning"></i>${label} Fetch Cooldown Active`;
    document.getElementById("cooldownModalBody").innerHTML = `
        <p class="mb-2">You already fetched <strong>${label}</strong> jobs recently.</p>
        <div class="alert alert-warning py-2 small mb-2">
            <strong>Cooldown ends in ${cooldown.remainingDays} ${dayWord}.</strong> Please try again after 5 days.
        </div>
        <div class="small text-muted">
            <div><strong>Last fetched:</strong> ${esc(lastDateStr)}</div>
            <div><strong>Available again:</strong> ${esc(endDateStr)}</div>
        </div>
    `;
    bootstrap.Modal.getOrCreateInstance(document.getElementById("fetchCooldownModal")).show();
}

async function openJobFetchModal(provider) {
    await loadFetchCooldowns();
    const cooldown = getEffectiveCooldown(provider);
    if (cooldown.inCooldown) {
        showCooldownPopup(provider, cooldown);
        return;
    }
    const modalId = provider === "naukri" ? "naukriModal" : "apifyModal";
    bootstrap.Modal.getOrCreateInstance(document.getElementById(modalId)).show();
}

function renderActiveResumeDetails() {
    const meta = document.getElementById("activeResumeMeta");
    const box = document.getElementById("resumeProfileDetails");
    const r = cachedResumes.find((item) => String(item.id) === String(getResumeId()));
    if (!r) {
        meta.textContent = "Select or upload a resume to begin.";
        box.textContent = "Select a resume to view extracted skills, education, and experience.";
        return;
    }
    meta.textContent = `${r.filename} • ${(r.skills || []).length} skills detected`;
    box.innerHTML = `
        <div class="mb-2"><strong>Skills:</strong><br>${(r.skills || []).map((s) => `<span class="skill-chip chip-info">${esc(s)}</span>`).join("") || "None"}</div>
        <div class="mb-2"><strong>Education:</strong> ${(r.education || []).map((e) => esc(e.degree)).join(", ") || "Not detected"}</div>
        <div><strong>Experience Entries:</strong> ${(r.experience || []).length}</div>
    `;
}

async function refreshSummary() {
    const d = await api("/dashboard/summary");
    document.getElementById("kpiTotalResumes").textContent = d.total_resumes;
    document.getElementById("kpiTotalJobs").textContent = d.total_jobs;
    document.getElementById("kpiMatchingJobs").textContent = d.matching_jobs;
    document.getElementById("kpiAvgScore").textContent = `${d.avg_compatibility_score}%`;
    document.getElementById("kpiApplications").textContent = d.applications_submitted;
    document.getElementById("kpiInterviews").textContent = d.interview_opportunities;

    const ctx = document.getElementById("applicationChart");
    if (!ctx || typeof Chart === "undefined") return;
    const c = d.application_status_counts || {};
    if (appChart) appChart.destroy();
    appChart = new Chart(ctx, {
        type: "doughnut",
        data: {
            labels: ["Applied", "Shortlisted", "Interview", "Offer", "Rejected"],
            datasets: [{ data: [c.applied || 0, c.shortlisted || 0, c.interview || 0, c.offer || 0, c.rejected || 0], backgroundColor: ["#3b82f6", "#8b5cf6", "#f59e0b", "#10b981", "#ef4444"] }],
        },
        options: { plugins: { legend: { position: "bottom" } } },
    });
}

async function loadResumes() {
    const data = await api("/resumes");
    cachedResumes = data.resumes || [];
    const sel = document.getElementById("activeResumeSelect");
    const prev = sel.value;
    sel.innerHTML = '<option value="">Select Active Resume...</option>' +
        cachedResumes.map((r) => `<option value="${r.id}">#${r.id} - ${esc(r.filename)}</option>`).join("");
    sel.value = prev || (cachedResumes[0]?.id ?? "");
    renderActiveResumeDetails();
}

function renderJobsPaginationBar() {
    const bar = document.getElementById("jobsPaginationBar");
    if (!bar) return;
    const total = displayedJobs.length;
    if (!total) {
        bar.innerHTML = "";
        return;
    }

    const shown = Math.min(visibleJobsLimit, total);
    const remaining = total - shown;
    let buttonsHtml = "";
    if (remaining > 0) {
        buttonsHtml = `
            <div class="d-flex gap-2">
                <button class="btn btn-sm btn-outline-primary" onclick="loadMoreJobs()"><i class="bi bi-plus-circle me-1"></i>Load 20 More</button>
                <button class="btn btn-sm btn-primary" onclick="showAllJobs()"><i class="bi bi-chevron-double-down me-1"></i>More (Show All ${total})</button>
            </div>
        `;
    } else if (total > INITIAL_JOBS_VISIBLE) {
        buttonsHtml = `
            <button class="btn btn-sm btn-outline-secondary" onclick="collapseJobsList()"><i class="bi bi-chevron-double-up me-1"></i>Show Less (Top ${INITIAL_JOBS_VISIBLE})</button>
        `;
    }

    bar.innerHTML = `
        <span class="small text-muted">Showing <strong>${shown}</strong> of <strong>${total}</strong> jobs</span>
        ${buttonsHtml}
    `;
}

function loadMoreJobs() {
    visibleJobsLimit += INITIAL_JOBS_VISIBLE;
    renderJobCards(displayedJobs, displayedJobsRanked, false);
}

function showAllJobs() {
    visibleJobsLimit = displayedJobs.length;
    renderJobCards(displayedJobs, displayedJobsRanked, false);
}

function collapseJobsList() {
    visibleJobsLimit = INITIAL_JOBS_VISIBLE;
    renderJobCards(displayedJobs, displayedJobsRanked, false);
}

function renderJobCards(items, isRanked = false, resetLimit = true) {
    displayedJobs = items || [];
    displayedJobsRanked = isRanked;
    if (resetLimit) {
        visibleJobsLimit = INITIAL_JOBS_VISIBLE;
    }

    const container = document.getElementById("jobsListContainer");
    if (!displayedJobs.length) {
        container.innerHTML = '<p class="text-muted small mb-0">No jobs found. Load sample jobs, paste a JD, or fetch from LinkedIn / Naukri.</p>';
        renderJobsPaginationBar();
        return;
    }

    const visibleItems = displayedJobs.slice(0, visibleJobsLimit);
    container.innerHTML = visibleItems.map((j) => {
        const id = j.job_id || j.id;
        const title = j.job_title || j.title;
        const matched = j.matched_skills || [...(j.matched_required_skills || []), ...(j.matched_preferred_skills || [])];
        const missing = j.missing_skills || [...(j.missing_required_skills || []), ...(j.missing_preferred_skills || [])];
        const skillsHtml = isRanked
            ? matched.map((s) => `<span class="skill-chip chip-match">${esc(s)}</span>`).join("") +
              missing.slice(0, 6).map((s) => `<span class="skill-chip chip-miss">${esc(s)}</span>`).join("")
            : (j.required_skills || []).slice(0, 10).map((s) => `<span class="skill-chip chip-info">${esc(s)}</span>`).join("");

        const scoreHtml = isRanked
            ? `<div class="d-flex align-items-center gap-2 mt-2" style="max-width:260px;">
                 <div class="progress flex-grow-1" style="height:7px;"><div class="progress-bar bg-${scoreColor(j.final_score)}" style="width:${j.final_score}%"></div></div>
                 <span class="fw-bold small text-${scoreColor(j.final_score)}">${j.final_score}%</span>
               </div>`
            : "";

        return `
            <div class="border rounded-3 p-3 mb-2">
                <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">
                    <div>
                        <div class="fw-semibold">${esc(title)}</div>
                        <div class="small text-muted">${esc(j.company || "Company N/A")} • ${esc(j.location || "Location N/A")}</div>
                        <div class="mt-1"><span class="badge bg-light text-dark border fw-normal"><i class="bi bi-clock-history me-1"></i>${esc(formatExperienceText(j))}</span></div>
                        ${scoreHtml}
                    </div>
                    <div class="d-flex gap-1 flex-shrink-0 flex-wrap">
                        ${buildApplyLinkHtml(j.apply_url)}
                        <button class="btn btn-sm btn-outline-primary" onclick="inspectSkillGap(${id})"><i class="bi bi-bar-chart-steps me-1"></i>Skill Gap</button>
                        <button class="btn btn-sm ${j.is_saved ? "btn-success" : "btn-outline-success"}" onclick="saveJobBookmark(${id})"><i class="bi ${j.is_saved ? "bi-bookmark-check-fill" : "bi-bookmark"} me-1"></i>${j.is_saved ? "Saved" : "Save"}</button>
                        <button class="btn btn-sm btn-outline-danger" onclick="deleteSingleJob(${id})" title="Delete job"><i class="bi bi-trash3"></i></button>
                    </div>
                </div>
                <div class="mt-2">${skillsHtml}</div>
            </div>
        `;
    }).join("");
    renderJobsPaginationBar();
}

async function loadJobs() {
    const data = await api("/jobs");
    const opts = data.jobs.map((j) => `<option value="${j.id}">#${j.id} - ${esc(j.title)}${j.company ? " (" + esc(j.company) + ")" : ""}</option>`).join("");
    document.getElementById("optimizeJobSelect").innerHTML = '<option value="">Optional Target Job...</option>' + opts;
    document.getElementById("interviewJobSelect").innerHTML = '<option value="">General Role Questions</option>' + opts;
    renderJobCards(data.jobs, false, true);
}

async function loadRecommendations(topK = 10) {
    const resumeId = getResumeId();
    const tbody = document.getElementById("overviewRecsBody");
    if (!resumeId) {
        tbody.innerHTML = '<tr><td colspan="5" class="text-muted text-center py-4">Select a resume above to view recommendations.</td></tr>';
        return [];
    }

    const params = new URLSearchParams();
    params.append("top_k", String(topK));
    const loc = document.getElementById("filterLocation").value.trim();
    const role = document.getElementById("filterRole").value.trim();
    const maxExp = document.getElementById("filterMaxExp").value.trim();
    if (loc) params.append("location", loc);
    if (role) params.append("role", role);
    if (maxExp !== "") params.append("max_experience", maxExp);

    const data = await api(`/recommendations/${resumeId}?${params.toString()}`);
    const recs = data.recommendations || [];
    if (!recs.length) {
        tbody.innerHTML = '<tr><td colspan="5" class="text-muted text-center py-4">No matching jobs found yet.</td></tr>';
        return [];
    }

    tbody.innerHTML = recs.slice(0, 6).map((r) => `
        <tr>
            <td>
                <div class="fw-semibold">${esc(r.title)}</div>
                <div class="small text-muted">${esc(r.company || "")}</div>
                <div class="small text-secondary">${esc(formatExperienceText(r))}</div>
            </td>
            <td class="small">${esc(r.location || "N/A")}</td>
            <td>
                <div class="d-flex align-items-center gap-2">
                    <div class="progress flex-grow-1" style="height:6px;"><div class="progress-bar bg-${scoreColor(r.final_score)}" style="width:${r.final_score}%"></div></div>
                    <span class="small fw-semibold">${r.final_score}%</span>
                </div>
            </td>
            <td>${r.missing_skills.slice(0, 3).map((s) => `<span class="skill-chip chip-miss">${esc(s)}</span>`).join("") || '<span class="text-success small">None</span>'}</td>
            <td>
                <div class="d-flex gap-1">
                    ${buildApplyLinkHtml(r.apply_url)}
                    <button class="btn btn-sm btn-outline-primary" onclick="inspectSkillGap(${r.job_id}, true)"><i class="bi bi-bar-chart-steps me-1"></i>Gap</button>
                </div>
            </td>
        </tr>
    `).join("");

    const top = recs[0];
    document.getElementById("overviewSkillGapBox").innerHTML = `
        <div class="mb-2"><strong>Top Match:</strong> ${esc(top.title)} (${top.final_score}%)</div>
        <div class="mb-1"><strong>Matched:</strong> ${top.matched_skills.map((s) => `<span class="skill-chip chip-match">${esc(s)}</span>`).join("") || "None"}</div>
        <div><strong>Missing:</strong> ${top.missing_skills.map((s) => `<span class="skill-chip chip-miss">${esc(s)}</span>`).join("") || "None"}</div>
    `;
    return recs;
}

async function filterJobsView() {
    try {
        const recs = await loadRecommendations(500);
        renderJobCards(recs, true, true);
        showToast(`Showing ${recs.length} filtered job(s).`);
    } catch (err) {
        showToast(sanitizeUiError(err.message));
    }
}

async function rankAllJobs() {
    const resumeId = getResumeId();
    if (!resumeId) return showToast("Please select a resume first.");

    const btn1 = document.getElementById("rankAllBtn");
    const btn2 = document.getElementById("topRankBtn");
    [btn1, btn2].forEach((b) => { if (b) b.disabled = true; });
    if (btn1) btn1.innerHTML = '<i class="bi bi-hourglass-split me-1"></i>Ranking...';

    try {
        const data = await api(`/matching/rank/${resumeId}`, { method: "POST" });
        renderJobCards(data.matches || [], true);
        switchPane("pane-jobs");
        showToast(`Ranked ${data.count} jobs against resume #${resumeId}.`);
        await Promise.all([refreshSummary(), loadRecommendations()]);
    } catch (err) {
        showToast(err.message);
    } finally {
        [btn1, btn2].forEach((b) => { if (b) b.disabled = false; });
        if (btn1) btn1.innerHTML = '<i class="bi bi-lightning-charge-fill me-1"></i>Rank All Against Resume';
    }
}

async function inspectSkillGap(jobId, openJobsPane = false) {
    const resumeId = getResumeId();
    if (!resumeId) return showToast("Please select a resume first.");
    if (openJobsPane) switchPane("pane-jobs");

    const matchedJob = displayedJobs.find((j) => Number(j.job_id || j.id) === Number(jobId));
    const applyBtnHtml = buildApplyLinkHtml(matchedJob?.apply_url, "Apply on Site");

    const gap = await api(`/matching/skill-gap/${resumeId}/${jobId}`);
    const panel = document.getElementById("skillGapDetailPanel");
    panel.style.display = "block";
    document.getElementById("skillGapDetailContent").innerHTML = `
        <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2">
            <p class="small mb-0"><strong>Target Role:</strong> ${esc(gap.job_title)}</p>
            ${applyBtnHtml}
        </div>
        <div class="mb-3">${gap.candidate_skill_levels.map((s) => `<span class="skill-chip chip-info">${esc(s.skill)}: ${esc(s.level)}</span>`).join("")}</div>
        ${gap.learning_roadmap.map((item) => `
            <div class="border rounded p-2 mb-2 small">
                <strong>${esc(item.skill)}</strong> <span class="badge bg-secondary">${esc(item.priority)}</span>
                <ul class="mb-1 mt-1">${item.roadmap_steps.map((st) => `<li>${esc(st)}</li>`).join("")}</ul>
                <div class="text-muted"><strong>Project:</strong> ${esc(item.recommended_project)} • <strong>Resource:</strong> ${esc(item.learning_resource)}</div>
            </div>
        `).join("") || '<div class="text-success small">No skill gaps found for this role.</div>'}
    `;
    panel.scrollIntoView({ behavior: "smooth" });
}

async function runResumeOptimizer() {
    const resumeId = getResumeId();
    if (!resumeId) return showToast("Please select a resume first.");
    const btn = document.getElementById("optimizeBtn");
    btn.disabled = true;
    btn.innerHTML = '<i class="bi bi-hourglass-split me-1"></i>...';
    try {
        const data = await api("/resume/optimize", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                resume_id: Number(resumeId),
                job_id: document.getElementById("optimizeJobSelect").value ? Number(document.getElementById("optimizeJobSelect").value) : null,
                target_role: document.getElementById("optimizeRoleInput").value.trim() || "Python Backend Developer",
            }),
        });
        document.getElementById("optimizerResultBox").innerHTML = `
            <div class="alert alert-info py-2 small">${esc(data.honesty_note)}</div>
            <div class="row g-2 mb-3">
                <div class="col-md-6"><div class="compare-box"><strong>Original Summary</strong>\n${esc(data.summary_comparison.original)}</div></div>
                <div class="col-md-6"><div class="compare-box border-success"><strong>Improved Summary</strong>\n${esc(data.summary_comparison.improved)}</div></div>
            </div>
            ${(data.suggested_keywords_to_learn_or_verify || []).length ? `<div><strong>Missing Keywords:</strong> ${data.suggested_keywords_to_learn_or_verify.map((k) => `<span class="skill-chip chip-miss">${esc(k)}</span>`).join("")}</div>` : ""}
        `;
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<i class="bi bi-magic me-1"></i>Optimize';
    }
}

async function seedSampleJobs() {
    const res = await api("/jobs/seed-samples", { method: "POST" });
    showToast(`Sample jobs: ${res.inserted} added, ${res.duplicates} already existed.`);
    await Promise.all([loadJobs(), refreshSummary(), loadRecommendations()]);
}

async function cleanupExpiredJobs() {
    const res = await api("/jobs/cleanup-expired?days=30", { method: "DELETE" });
    showToast(res.message);
    await Promise.all([loadJobs(), refreshSummary(), loadRecommendations()]);
}

async function cleanupDuplicateJobs() {
    const res = await api("/jobs/cleanup-duplicates", { method: "DELETE" });
    showToast(res.message);
    await Promise.all([loadJobs(), refreshSummary(), loadRecommendations()]);
}

async function deleteSingleJob(jobId) {
    await api(`/jobs/${jobId}`, { method: "DELETE" });
    showToast(`Job #${jobId} deleted.`);
    await Promise.all([loadJobs(), refreshSummary(), loadRecommendations(), loadSavedJobs()]);
}

async function saveJobBookmark(jobId) {
    const resumeId = getResumeId();
    if (!resumeId) return showToast("Please select a resume first.");
    const res = await api("/recommendations/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resume_id: Number(resumeId), job_id: Number(jobId) }),
    });
    showToast(res.message);
    await loadSavedJobs();
}

async function loadSavedJobs() {
    const resumeId = getResumeId();
    const box = document.getElementById("savedJobsContainer");
    if (!resumeId) { box.textContent = "Select a resume to view saved jobs."; return; }
    const data = await api(`/recommendations/saved/${resumeId}`);
    box.innerHTML = data.saved_jobs.length
        ? data.saved_jobs.map((j) => `
            <div class="d-flex justify-content-between align-items-center border-bottom py-2 gap-2">
                <div><strong>${esc(j.title)}</strong><div class="text-muted">${esc(j.company || "")}</div></div>
                <div class="d-flex gap-1 flex-shrink-0">
                    ${buildApplyLinkHtml(j.apply_url)}
                    <button class="btn btn-sm btn-outline-danger" onclick="removeSaved(${j.id})"><i class="bi bi-bookmark-x me-1"></i>Remove</button>
                </div>
            </div>`).join("")
        : "No saved jobs yet.";
}

async function removeSaved(jobId) {
    await api(`/recommendations/saved/${getResumeId()}/${jobId}`, { method: "DELETE" });
    await loadSavedJobs();
    showToast("Saved job removed.");
}

async function generateInterviewSet() {
    const btn = document.getElementById("genInterviewBtn");
    btn.disabled = true;
    btn.innerHTML = '<i class="bi bi-hourglass-split me-1"></i>Generating...';
    try {
        const jobVal = document.getElementById("interviewJobSelect").value;
        const data = await api("/interview/generate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                resume_id: getResumeId() ? Number(getResumeId()) : null,
                job_id: jobVal ? Number(jobVal) : null,
                role: document.getElementById("interviewRoleInput").value.trim() || "Python Backend Developer",
            }),
        });
        document.getElementById("interviewQuestionsContainer").innerHTML = data.questions.map((q) => `
            <div class="border rounded-3 p-3 mb-3">
                <span class="badge ${q.question_type === "hr" ? "bg-info text-dark" : "bg-primary"} mb-2">${esc(q.question_type.toUpperCase())}</span>
                <h6 class="mb-2">${esc(q.question)}</h6>
                <details class="mb-2 small"><summary class="text-primary" style="cursor:pointer;">Show Sample Answer</summary><div class="mt-1 text-muted">${esc(q.sample_answer || "")}</div></details>
                <div class="input-group input-group-sm">
                    <input type="text" id="ans-${q.id}" class="form-control" placeholder="Type your practice answer...">
                    <button class="btn btn-outline-success" onclick="submitInterviewAnswer(${q.id})"><i class="bi bi-check-circle me-1"></i>Evaluate</button>
                </div>
                <div id="eval-${q.id}" class="small mt-2"></div>
            </div>
        `).join("");
        showToast(`Generated ${data.count} interview questions.`);
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<i class="bi bi-cpu-fill me-1"></i>Generate Questions';
    }
}

async function submitInterviewAnswer(questionId) {
    const answer = document.getElementById(`ans-${questionId}`).value.trim();
    if (!answer) return showToast("Please enter an answer first.");
    const data = await api("/interview/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_id: questionId, candidate_answer: answer }),
    });
    const q = data.question;
    document.getElementById(`eval-${questionId}`).innerHTML = `Score: <strong>${q.score}/100</strong> — ${esc(q.feedback)}`;
}

async function loadApplications() {
    const data = await api("/applications");
    const tbody = document.getElementById("applicationsTableBody");
    tbody.innerHTML = data.applications.length
        ? data.applications.map((a) => `
            <tr>
                <td class="fw-semibold">${esc(a.company)}</td>
                <td>${esc(a.job_title)}</td>
                <td class="small">${esc(a.applied_date)}</td>
                <td><select class="form-select form-select-sm" onchange="updateAppStatus(${a.id}, this.value)">
                    ${["applied", "shortlisted", "interview", "offer", "rejected"].map((s) => `<option value="${s}" ${a.status === s ? "selected" : ""}>${s}</option>`).join("")}
                </select></td>
                <td><button class="btn btn-sm btn-outline-danger" onclick="deleteApp(${a.id})"><i class="bi bi-trash3 me-1"></i>Delete</button></td>
            </tr>`).join("")
        : '<tr><td colspan="5" class="text-muted text-center py-3">No applications tracked yet.</td></tr>';
}

async function updateAppStatus(appId, status) {
    await api(`/applications/${appId}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }) });
    await refreshSummary();
    showToast("Application status updated.");
}

async function deleteApp(appId) {
    await api(`/applications/${appId}`, { method: "DELETE" });
    await Promise.all([loadApplications(), refreshSummary()]);
    showToast("Application deleted.");
}

// Event Listeners
document.querySelectorAll(".sidebar .nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchPane(btn.dataset.pane));
});

document.getElementById("activeResumeSelect").addEventListener("change", async () => {
    renderActiveResumeDetails();
    await Promise.all([loadRecommendations(), loadSavedJobs()]);
});

document.getElementById("resumeUploadForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const file = document.getElementById("resumeFileInput").files[0];
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    try {
        const d = await api("/resume/upload", { method: "POST", body: formData });
        document.getElementById("resumeUploadResult").innerHTML = `<div class="alert ${d.is_duplicate ? "alert-warning" : "alert-success"} py-2 small">${esc(d.message)} (ID: ${d.resume_id})</div>`;
        await loadResumes();
        document.getElementById("activeResumeSelect").value = d.resume_id;
        renderActiveResumeDetails();
        await Promise.all([refreshSummary(), loadRecommendations(), loadSavedJobs()]);
    } catch (err) {
        showToast(err.message);
    }
});

document.getElementById("jobCreateForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const d = await api("/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ description: document.getElementById("jdTextInput").value.trim() }) });
    e.target.reset();
    bootstrap.Modal.getInstance(document.getElementById("pasteJobModal")).hide();
    showToast(`${d.message} (ID: ${d.job_id})`);
    await Promise.all([loadJobs(), refreshSummary(), loadRecommendations()]);
});

document.getElementById("apifyFetchForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await loadFetchCooldowns();
    const cooldown = getEffectiveCooldown("linkedin");
    if (cooldown.inCooldown) {
        bootstrap.Modal.getOrCreateInstance(document.getElementById("apifyModal")).hide();
        showCooldownPopup("linkedin", cooldown);
        return;
    }

    const btn = document.getElementById("apifySubmitBtn");
    btn.disabled = true;
    btn.innerHTML = '<i class="bi bi-hourglass-split me-1"></i>Fetching...';
    try {
        const dist = document.getElementById("apifyDistance").value.trim();
        const d = await api("/apify/fetch-jobs", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                keywords: document.getElementById("apifyKeywords").value.trim(),
                location: document.getElementById("apifyLocation").value.trim() || null,
                geo_id: document.getElementById("apifyGeoId").value.trim() || null,
                distance: dist !== "" ? Number(dist) : null,
                date_posted: document.getElementById("apifyDatePosted").value,
                count: Number(document.getElementById("apifyCount").value) || 10,
            }),
        });
        setLocalFetchTimestamp("linkedin");
        bootstrap.Modal.getInstance(document.getElementById("apifyModal")).hide();
        showToast(`Fetched ${d.fetched_count} LinkedIn jobs (${d.inserted} saved, ${d.duplicates} duplicates). Next fetch in 5 days.`);
        await Promise.all([loadJobs(), refreshSummary(), loadRecommendations(), loadFetchCooldowns()]);
    } catch (err) {
        showToast(sanitizeUiError(err.message));
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<i class="bi bi-linkedin me-1"></i>Fetch Jobs';
    }
});

document.getElementById("naukriFetchForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await loadFetchCooldowns();
    const cooldown = getEffectiveCooldown("naukri");
    if (cooldown.inCooldown) {
        bootstrap.Modal.getOrCreateInstance(document.getElementById("naukriModal")).hide();
        showCooldownPopup("naukri", cooldown);
        return;
    }

    const btn = document.getElementById("naukriSubmitBtn");
    const defaultHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<i class="bi bi-hourglass-split me-1"></i>Fetching...';
    try {
        const expVal = document.getElementById("naukriExperience").value.trim();
        const wfhVal = document.getElementById("naukriWfhType").value;
        const d = await api("/apify/fetch-naukri-jobs", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                keywords: document.getElementById("naukriKeywords").value.trim(),
                location: document.getElementById("naukriLocation").value.trim() || null,
                experience: expVal !== "" ? Number(expVal) : null,
                wfh_type: wfhVal ? [wfhVal] : null,
                job_age: document.getElementById("naukriJobAge").value,
                sort: document.getElementById("naukriSort").value,
                limit: Number(document.getElementById("naukriLimit").value) || 20,
            }),
        });
        setLocalFetchTimestamp("naukri");
        bootstrap.Modal.getInstance(document.getElementById("naukriModal")).hide();
        showToast(`Fetched ${d.fetched_count} Naukri jobs (${d.inserted} saved, ${d.duplicates} duplicates). Next fetch in 5 days.`);
        await Promise.all([loadJobs(), refreshSummary(), loadRecommendations(), loadFetchCooldowns()]);
    } catch (err) {
        showToast(sanitizeUiError(err.message));
    } finally {
        btn.disabled = false;
        btn.innerHTML = defaultHtml;
    }
});

document.getElementById("applicationForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/applications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            company: document.getElementById("appCompany").value,
            job_title: document.getElementById("appTitle").value,
            status: document.getElementById("appStatus").value,
            applied_date: document.getElementById("appDate").value,
            notes: document.getElementById("appNotes").value || null,
            resume_id: getResumeId() ? Number(getResumeId()) : null,
        }),
    });
    e.target.reset();
    document.getElementById("appDate").valueAsDate = new Date();
    await Promise.all([loadApplications(), refreshSummary()]);
    showToast("Application tracked.");
});

window.addEventListener("DOMContentLoaded", async () => {
    const appDate = document.getElementById("appDate");
    if (appDate) appDate.valueAsDate = new Date();
    await loadResumes();
    await Promise.all([loadJobs(), refreshSummary(), loadRecommendations(), loadSavedJobs(), loadApplications(), loadFetchCooldowns()]);
});
