/**
 * FeedbackAI — Frontend Application Logic
 * Star Rating, Anonymous Toggle, AJAX Submission with CSRF,
 * 6-Chart Admin Analytics, Floating & Full-Page AI Assistant, Cross-Platform Snippets.
 */

document.addEventListener("DOMContentLoaded", () => {
    initStarRatingWidget();
    initAnonymousToggle();
    initFeedbackFormValidation();
    initAdminDashboard();
    initPublicChatbot();
    initFullPageAssistant();
    initPlatformIntegrationModal();
});

function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
}

/* ==========================================================================
   1. INTERACTIVE STAR RATING & ANONYMOUS TOGGLE
   ========================================================================== */
function initStarRatingWidget() {
    const starInputs = document.querySelectorAll('.star-rating-wrapper input[type="radio"]');
    const previewLabel = document.getElementById('ratingPreviewLabel');
    if (!starInputs.length || !previewLabel) return;

    const ratingDescriptions = {
        '1': '★☆☆☆☆ (1/5) - Poor',
        '2': '★★☆☆☆ (2/5) - Fair',
        '3': '★★★☆☆ (3/5) - Good',
        '4': '★★★★☆ (4/5) - Very Good',
        '5': '★★★★★ (5/5) - Excellent'
    };

    starInputs.forEach(input => {
        input.addEventListener('change', (e) => {
            previewLabel.textContent = ratingDescriptions[e.target.value] || `${e.target.value} Stars`;
        });
    });
}

function initAnonymousToggle() {
    const toggle = document.getElementById('isAnonymousToggle');
    const identityGroup = document.getElementById('identityFieldsGroup');
    const nameInput = document.getElementById('name');
    const emailInput = document.getElementById('email');

    if (!toggle || !identityGroup) return;

    function sync() {
        const anon = toggle.checked;
        identityGroup.classList.toggle('d-none', anon);
        if (nameInput) nameInput.required = !anon;
        if (emailInput) emailInput.required = !anon;
    }

    toggle.addEventListener('change', sync);
    sync();
}

/* ==========================================================================
   2. CLIENT-SIDE VALIDATION & AJAX FEEDBACK SUBMISSION
   ========================================================================== */
function initFeedbackFormValidation() {
    const form = document.getElementById('feedbackForm');
    const alertBox = document.getElementById('formAlertBox');
    if (!form) return;

    const DRAFT_KEY = 'feedbackai_form_draft';
    const hasQueryDept = new URLSearchParams(window.location.search).has('dept');
    const hasQueryCat = new URLSearchParams(window.location.search).has('category');

    function saveDraft() {
        try {
            const ratingEl = document.querySelector('.star-rating-wrapper input[type="radio"]:checked');
            const draft = {
                name: (document.getElementById('name') || {}).value || '',
                email: (document.getElementById('email') || {}).value || '',
                category_id: (document.getElementById('category_id') || {}).value || '',
                department_id: (document.getElementById('department_id') || {}).value || '',
                rating: ratingEl ? ratingEl.value : '',
                comments: (document.getElementById('comments') || {}).value || '',
                suggestions: (document.getElementById('suggestions') || {}).value || '',
                is_anonymous: Boolean((document.getElementById('isAnonymousToggle') || {}).checked)
            };
            localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
        } catch {
            // Ignore storage errors
        }
    }

    function restoreDraft() {
        try {
            const raw = localStorage.getItem(DRAFT_KEY);
            if (!raw) return;
            const draft = JSON.parse(raw);
            if (!draft || typeof draft !== 'object') return;

            const nameEl = document.getElementById('name');
            const emailEl = document.getElementById('email');
            const catEl = document.getElementById('category_id');
            const deptEl = document.getElementById('department_id');
            const commentsEl = document.getElementById('comments');
            const suggestionsEl = document.getElementById('suggestions');
            const anonEl = document.getElementById('isAnonymousToggle');

            if (nameEl && !nameEl.value && draft.name) nameEl.value = draft.name;
            if (emailEl && !emailEl.value && draft.email) emailEl.value = draft.email;
            if (catEl && !hasQueryCat && draft.category_id) catEl.value = draft.category_id;
            if (deptEl && !hasQueryDept && draft.department_id) deptEl.value = draft.department_id;
            if (commentsEl && draft.comments) commentsEl.value = draft.comments;
            if (suggestionsEl && draft.suggestions) suggestionsEl.value = draft.suggestions;
            if (anonEl && typeof draft.is_anonymous === 'boolean') {
                anonEl.checked = draft.is_anonymous;
                anonEl.dispatchEvent(new Event('change'));
            }
            if (draft.rating) {
                const star = document.getElementById(`star${draft.rating}`);
                if (star) {
                    star.checked = true;
                    star.dispatchEvent(new Event('change'));
                }
            }
        } catch {
            // Ignore storage errors
        }
    }

    restoreDraft();
    form.addEventListener('input', saveDraft);
    form.addEventListener('change', saveDraft);

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (alertBox) alertBox.classList.add('d-none');

        const anonToggle = document.getElementById('isAnonymousToggle');
        const isAnonymous = anonToggle ? anonToggle.checked : false;
        const nameInput = document.getElementById('name');
        const emailInput = document.getElementById('email');
        const commentsInput = document.getElementById('comments');
        const suggestionsInput = document.getElementById('suggestions');
        const categoryInput = document.getElementById('category_id');
        const deptInput = document.getElementById('department_id');
        const channelInput = form.querySelector('input[name="submission_channel"]');
        const ratingSelected = document.querySelector('.star-rating-wrapper input[type="radio"]:checked');

        const name = nameInput ? nameInput.value.trim() : '';
        const email = emailInput ? emailInput.value.trim() : '';
        const comments = commentsInput ? commentsInput.value.trim() : '';
        const suggestions = suggestionsInput ? suggestionsInput.value.trim() : '';
        const rating = ratingSelected ? ratingSelected.value : null;

        if (!isAnonymous) {
            if (!name || name.length < 2) {
                showFormAlert('Please enter your full name (at least 2 characters).', 'danger');
                if (nameInput) nameInput.focus();
                return;
            }
            const emailRegex = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
            if (!email || !emailRegex.test(email)) {
                showFormAlert('Please enter a valid email address.', 'danger');
                if (emailInput) emailInput.focus();
                return;
            }
        }

        if (!rating) {
            showFormAlert('Please select a star rating from 1 to 5.', 'danger');
            return;
        }

        if (!comments || comments.length < 5) {
            showFormAlert('Comments must be at least 5 characters long.', 'danger');
            if (commentsInput) commentsInput.focus();
            return;
        }

        const submitBtn = document.getElementById('submitBtn');
        const originalBtnText = submitBtn.innerHTML;
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span> Submitting & Analyzing...';

        try {
            const response = await fetch('/submit-feedback', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Accept': 'application/json',
                    'X-CSRF-Token': getCsrfToken()
                },
                body: JSON.stringify({
                    name: isAnonymous ? 'Anonymous' : name,
                    email: isAnonymous ? '' : email,
                    is_anonymous: isAnonymous,
                    rating: parseInt(rating, 10),
                    category_id: categoryInput && categoryInput.value ? parseInt(categoryInput.value, 10) : null,
                    department_id: deptInput && deptInput.value ? parseInt(deptInput.value, 10) : null,
                    comments,
                    suggestions,
                    source: channelInput ? channelInput.value : 'web',
                    submission_channel: channelInput ? channelInput.value : 'web'
                })
            });

            const result = await response.json();
            if (response.ok && result.success) {
                try { localStorage.removeItem(DRAFT_KEY); } catch {}
                let extra = `Reference ID: ${result.reference_id}`;
                if (result.complaint_reference_id) {
                    extra += ` | Complaint Ticket: ${result.complaint_reference_id} (trackable on Track Status page)`;
                }
                showFormAlert(`${result.message} ${extra}`, 'success');
                form.reset();
                if (anonToggle) {
                    anonToggle.checked = false;
                    anonToggle.dispatchEvent(new Event('change'));
                }
                const previewLabel = document.getElementById('ratingPreviewLabel');
                if (previewLabel) previewLabel.textContent = 'Select 1-5 Stars';
            } else {
                showFormAlert(result.error || 'Submission failed. Please verify your inputs.', 'danger');
            }
        } catch (err) {
            showFormAlert('Network error while submitting feedback. Please try again.', 'danger');
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = originalBtnText;
        }
    });

    function showFormAlert(message, type) {
        if (!alertBox) return;
        alertBox.className = `alert-custom alert-${type}-custom mb-4`;
        const icon = type === 'success' ? 'fa-check-circle' : 'fa-exclamation-circle';
        alertBox.innerHTML = `<i class="fas ${icon} fa-lg"></i> <div>${message}</div>`;
        alertBox.classList.remove('d-none');
        alertBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
}

/* ==========================================================================
   3. ADMIN DASHBOARD 6-CHART ANALYTICS & LIVE SEARCH
   ========================================================================== */
function initAdminDashboard() {
    const tableSearchInput = document.getElementById('tableSearchInput');
    if (tableSearchInput) {
        tableSearchInput.addEventListener('input', (e) => {
            const query = e.target.value.toLowerCase().trim();
            document.querySelectorAll('#feedbackTableBody tr').forEach(row => {
                row.style.display = row.textContent.toLowerCase().includes(query) ? '' : 'none';
            });
        });
    }

    const ratingCanvas = document.getElementById('ratingDistributionChart');
    if (!ratingCanvas) return;

    renderAdminCharts();
}

async function renderAdminCharts() {
    try {
        const res = await fetch('/api/admin/analytics');
        const data = await res.json();
        if (!res.ok || !data.success) return;

        const charts = data.charts;
        const axisOpts = {
            y: { beginAtZero: true, ticks: { color: '#94a3b8', stepSize: 1 }, grid: { color: 'rgba(255,255,255,0.05)' } },
            x: { ticks: { color: '#94a3b8' }, grid: { display: false } }
        };

        // 1. Rating Distribution
        const rDist = charts.rating_distribution || {};
        new Chart(document.getElementById('ratingDistributionChart'), {
            type: 'bar',
            data: {
                labels: ['1★', '2★', '3★', '4★', '5★'],
                datasets: [{
                    label: 'Submissions',
                    data: [rDist['1'] || 0, rDist['2'] || 0, rDist['3'] || 0, rDist['4'] || 0, rDist['5'] || 0],
                    backgroundColor: ['#f43f5e', '#fb923c', '#facc15', '#38bdf8', '#10b981'],
                    borderRadius: 8
                }]
            },
            options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: axisOpts }
        });

        // 2. Sentiment Breakdown
        const sent = charts.sentiment_distribution || {};
        new Chart(document.getElementById('sentimentChart'), {
            type: 'doughnut',
            data: {
                labels: ['Positive', 'Neutral', 'Negative'],
                datasets: [{
                    data: [sent.positive || 0, sent.neutral || 0, sent.negative || 0],
                    backgroundColor: ['#10b981', '#94a3b8', '#f43f5e'],
                    borderWidth: 0
                }]
            },
            options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: '#cbd5e1' } } } }
        });

        // 3. Monthly / Weekly Submission Trend
        const trends = (charts.weekly_trends && charts.weekly_trends.length) ? charts.weekly_trends : (charts.monthly_trends || []);
        new Chart(document.getElementById('feedbackTrendChart'), {
            type: 'line',
            data: {
                labels: trends.length ? trends.map(t => t.period) : ['No Data'],
                datasets: [{
                    label: 'Submissions',
                    data: trends.length ? trends.map(t => t.count) : [0],
                    borderColor: '#818cf8',
                    backgroundColor: 'rgba(129, 140, 248, 0.16)',
                    fill: true,
                    tension: 0.35
                }]
            },
            options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: axisOpts }
        });

        // 4. Department Comparison (Avg Rating)
        const depts = (charts.department_comparison || []).slice(0, 7);
        new Chart(document.getElementById('departmentChart'), {
            type: 'bar',
            data: {
                labels: depts.length ? depts.map(d => d.name.slice(0, 16)) : ['No Data'],
                datasets: [{
                    label: 'Avg Rating',
                    data: depts.length ? depts.map(d => d.avg_rating) : [0],
                    backgroundColor: '#38bdf8',
                    borderRadius: 6
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true, max: 5, ticks: { color: '#94a3b8' }, grid: { color: 'rgba(255,255,255,0.05)' } }, x: axisOpts.x }
            }
        });

        // 5. Category-wise Complaints
        const cats = (charts.category_complaints || []).slice(0, 6);
        new Chart(document.getElementById('categoryComplaintChart'), {
            type: 'bar',
            data: {
                labels: cats.length ? cats.map(c => c.category.slice(0, 16)) : ['None'],
                datasets: [{
                    label: 'Complaints',
                    data: cats.length ? cats.map(c => c.count) : [0],
                    backgroundColor: '#a855f7',
                    borderRadius: 6
                }]
            },
            options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: axisOpts }
        });

        // 6. Complaint Resolution Stats
        const cmpStats = charts.complaint_status_stats || {};
        const statusLabels = Object.keys(cmpStats);
        new Chart(document.getElementById('complaintStatusChart'), {
            type: 'pie',
            data: {
                labels: statusLabels.length ? statusLabels : ['No Complaints'],
                datasets: [{
                    data: statusLabels.length ? statusLabels.map(k => cmpStats[k]) : [1],
                    backgroundColor: ['#6366f1', '#38bdf8', '#f59e0b', '#8b5cf6', '#10b981', '#f43f5e'],
                    borderWidth: 0
                }]
            },
            options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: '#cbd5e1' } } } }
        });
    } catch (err) {
        console.error('Chart initialization error:', err);
    }
}

/* ==========================================================================
   4. SHARED CHAT CLIENT HELPER (FLOATING WIDGET + FULL-PAGE ASSISTANT)
   ========================================================================== */
function createChatController({ messagesBox, form, input, sendBtn, statusBadge, chips, resetBtn }) {
    const HISTORY_KEY = 'feedbackai_chat_history';
    const SESSION_KEY = 'feedbackai_chat_session_id';
    const WELCOME =
        "Hello! I'm FeedbackAI Assistant. Tell me about a campus experience or complaint (e.g., canteen, classrooms, labs, hostel), or ask how anonymous feedback and tracking work.";

    function loadHistory() {
        try {
            const parsed = JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]');
            return Array.isArray(parsed) && parsed.length ? parsed : [{ role: 'bot', text: WELCOME }];
        } catch {
            return [{ role: 'bot', text: WELCOME }];
        }
    }

    function saveHistory(items) {
        try {
            localStorage.setItem(HISTORY_KEY, JSON.stringify(items));
        } catch {
            // Ignore storage errors
        }
    }

    let history = loadHistory();

    function render() {
        messagesBox.innerHTML = '';
        history.forEach(m => {
            const div = document.createElement('div');
            div.className = `chatbot-msg ${m.role === 'user' ? 'chatbot-msg-user' : 'chatbot-msg-bot'}`;
            div.textContent = m.text;
            messagesBox.appendChild(div);
        });
        messagesBox.scrollTop = messagesBox.scrollHeight;
    }

    async function hydrateFromServer() {
        let sid = null;
        try { sid = localStorage.getItem(SESSION_KEY); } catch {}
        if (!sid) return;
        try {
            const res = await fetch(`/api/chat/history?session_id=${encodeURIComponent(sid)}`);
            const data = await res.json();
            if (res.ok && data.success && Array.isArray(data.messages) && data.messages.length) {
                history = [{ role: 'bot', text: WELCOME }, ...data.messages];
                saveHistory(history);
                render();
            }
        } catch {
            // Ignore hydration failure
        }
    }

    async function sendMessage(raw) {
        const text = raw.trim();
        if (!text) return;

        history.push({ role: 'user', text });
        saveHistory(history);
        render();
        input.value = '';

        const typing = document.createElement('div');
        typing.className = 'chatbot-msg chatbot-msg-bot';
        typing.innerHTML = '<div class="chatbot-typing"><span></span><span></span><span></span></div>';
        messagesBox.appendChild(typing);
        messagesBox.scrollTop = messagesBox.scrollHeight;

        input.disabled = true;
        if (sendBtn) sendBtn.disabled = true;

        try {
            let sid = null;
            try { sid = localStorage.getItem(SESSION_KEY); } catch {}
            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
                body: JSON.stringify({
                    message: text,
                    session_id: sid || null
                })
            });
            const data = await res.json();
            typing.remove();

            if (res.ok && data.success) {
                if (data.session_id) {
                    try { localStorage.setItem(SESSION_KEY, data.session_id); } catch {}
                }
                if (statusBadge) {
                    statusBadge.textContent = data.provider === 'gemini' ? 'Powered by Gemini AI' : 'FeedbackAI Assistant';
                }
                history.push({ role: 'bot', text: data.reply });
            } else {
                history.push({ role: 'bot', text: data.error || 'Unable to process message right now.' });
            }
        } catch {
            typing.remove();
            history.push({ role: 'bot', text: 'Network error contacting FeedbackAI Assistant.' });
        } finally {
            saveHistory(history);
            render();
            input.disabled = false;
            if (sendBtn) sendBtn.disabled = false;
            input.focus();
        }
    }

    form.addEventListener('submit', (e) => {
        e.preventDefault();
        sendMessage(input.value);
    });

    if (chips) {
        chips.forEach(chip => {
            chip.addEventListener('click', () => sendMessage(chip.getAttribute('data-prompt') || chip.textContent));
        });
    }

    if (resetBtn) {
        resetBtn.addEventListener('click', () => {
            history = [{ role: 'bot', text: WELCOME }];
            try {
                localStorage.removeItem(HISTORY_KEY);
                localStorage.removeItem(SESSION_KEY);
            } catch {}
            render();
        });
    }

    render();
    hydrateFromServer();
    return { render };
}

function initPublicChatbot() {
    const toggleBtn = document.getElementById('chatbotToggleBtn');
    const heroOpenBtn = document.getElementById('openChatbotHeroBtn');
    const chatWindow = document.getElementById('chatbotWindow');
    const closeBtn = document.getElementById('chatbotCloseBtn');
    const messagesBox = document.getElementById('chatbotMessages');
    const form = document.getElementById('chatbotForm');
    const input = document.getElementById('chatbotInput');

    if (!toggleBtn || !chatWindow || !messagesBox || !form || !input) return;

    const controller = createChatController({
        messagesBox,
        form,
        input,
        sendBtn: document.getElementById('chatbotSendBtn'),
        statusBadge: document.getElementById('chatbotModeBadge'),
        chips: document.querySelectorAll('.chatbot-chip'),
        resetBtn: document.getElementById('chatbotClearBtn')
    });

    function openChat() {
        chatWindow.classList.remove('d-none');
        toggleBtn.setAttribute('aria-expanded', 'true');
        controller.render();
        input.focus();
    }

    function closeChat() {
        chatWindow.classList.add('d-none');
        toggleBtn.setAttribute('aria-expanded', 'false');
    }

    toggleBtn.addEventListener('click', () => chatWindow.classList.contains('d-none') ? openChat() : closeChat());
    if (heroOpenBtn) heroOpenBtn.addEventListener('click', openChat);
    if (closeBtn) closeBtn.addEventListener('click', closeChat);
}

function initFullPageAssistant() {
    const messagesBox = document.getElementById('fullChatMessages');
    const form = document.getElementById('fullChatForm');
    const input = document.getElementById('fullChatInput');
    if (!messagesBox || !form || !input) return;

    createChatController({
        messagesBox,
        form,
        input,
        sendBtn: document.getElementById('fullChatSendBtn'),
        statusBadge: document.getElementById('fullChatStatus'),
        chips: document.querySelectorAll('.full-chat-chip'),
        resetBtn: document.getElementById('fullChatResetBtn')
    });
}

/* ==========================================================================
   5. CROSS-PLATFORM INTEGRATION SNIPPETS MODAL
   ========================================================================== */
function initPlatformIntegrationModal() {
    const jsEl = document.getElementById('snippetJs');
    const pyEl = document.getElementById('snippetPy');
    const curlEl = document.getElementById('snippetCurl');
    if (!jsEl || !pyEl || !curlEl) return;

    const baseUrl = window.location.origin;

    jsEl.textContent = `fetch("${baseUrl}/api/feedback", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    name: "Aarav Sharma",
    email: "aarav@college.edu",
    rating: 5,
    category: "canteen-food",
    comments: "Submitted from our external portal!",
    source: "external-web"
  })
}).then(r => r.json()).then(console.log);`;

    pyEl.textContent = `import requests

resp = requests.post(
    "${baseUrl}/api/feedback",
    json={
        "name": "Aarav Sharma",
        "email": "aarav@college.edu",
        "rating": 2,
        "category": "hostel-facilities",
        "comments": "Water supply issue in Hostel Block B.",
        "source": "mobile-app",
    },
    timeout=10,
)
print(resp.status_code, resp.json())`;

    curlEl.textContent = `curl -X POST "${baseUrl}/api/chat" \\
  -H "Content-Type: application/json" \\
  -d '{"message": "The college canteen food quality is very poor."}'`;

    document.querySelectorAll('.copy-snippet-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const target = document.getElementById(btn.getAttribute('data-target'));
            if (!target) return;
            try {
                await navigator.clipboard.writeText(target.textContent);
                const orig = btn.innerHTML;
                btn.innerHTML = '<i class="fas fa-check me-1"></i>Copied';
                setTimeout(() => { btn.innerHTML = orig; }, 1400);
            } catch {
                // Ignore clipboard denial
            }
        });
    });
}
