/**
 * CompeteAI Frontend Application - Enterprise Edition
 * High-performance SPA with real-time strategic intelligence.
 */

document.addEventListener('DOMContentLoaded', () => {
    // State
    let currentAnalysis = null;
    let competitorInputs = [];
    let socket = null;
    let currentAnalysisId = null;
    const MAX_COMPETITORS = 5;

    // DOM Elements
    const elements = {
        companyInput: document.getElementById('company-input'),
        industryInput: document.getElementById('industry-input'),
        competitorsList: document.getElementById('competitors-list'),
        addCompetitorBtn: document.getElementById('add-competitor-btn'),
        analyzeBtn: document.getElementById('analyze-btn'),
        companyCharCount: document.getElementById('company-char-count'),

        inputSection: document.getElementById('input-section'),
        loadingSection: document.getElementById('loading-section'),
        errorSection: document.getElementById('error-section'),
        resultsSection: document.getElementById('results-section'),

        steps: [
            document.getElementById('step-1'),
            document.getElementById('step-2'),
            document.getElementById('step-3'),
            document.getElementById('step-4'),
        ],
        progressFill: document.getElementById('progress-fill'),

        errorMessage: document.getElementById('error-message'),
        retryBtn: document.getElementById('retry-btn'),

        newAnalysisBtn: document.getElementById('new-analysis-btn'),
        exportBtn: document.getElementById('export-btn'),
        resultsSubtitle: document.getElementById('results-subtitle'),

        companyName: document.querySelector('.company-name'),
        companyStrengths: document.getElementById('company-strengths'),
        companyWeaknesses: document.getElementById('company-weaknesses'),
        competitorsGrid: document.getElementById('competitors-grid'),
        swotStrengths: document.getElementById('swot-strengths'),
        swotWeaknesses: document.getElementById('swot-weaknesses'),
        swotOpportunities: document.getElementById('swot-opportunities'),
        swotThreats: document.getElementById('swot-threats'),
        marketOpportunities: document.getElementById('market-opportunities'),
        strategyText: document.querySelector('.strategy-text'),
        quickwinsChecklist: document.getElementById('quickwins-checklist'),
        reportTimestamp: document.getElementById('report-timestamp'),
        navStatus: document.getElementById('nav-status'),
        demoModeBtn: document.getElementById('demo-mode-btn'),
    };

    init();

    function init() {
        checkServiceHealth();
        elements.companyInput.addEventListener('input', updateCharCount);
        elements.companyInput.addEventListener('input', validateForm);
        elements.industryInput.addEventListener('input', validateForm);
        elements.addCompetitorBtn.addEventListener('click', () => addCompetitor());
        elements.analyzeBtn.addEventListener('click', () => handleSubmit());
        elements.retryBtn.addEventListener('click', () => resetToNewAnalysis());
        elements.newAnalysisBtn.addEventListener('click', resetToNewAnalysis);
        elements.exportBtn.addEventListener('click', exportReport);
        elements.demoModeBtn.addEventListener('click', loadDemoData);

        validateForm();
        updateCharCount();
        addCompetitor();

        // Initialize WebSocket
        socket = io({ transports: ['websocket', 'polling'] });
        socket.on('connect', () => {
            if (currentAnalysisId) socket.emit('join', { analysis_id: currentAnalysisId });
        });
        socket.on('analysis_update', handleAnalysisUpdate);
    }

    // ===== COMPETITOR MANAGEMENT =====
    function addCompetitor() {
        if (competitorInputs.length >= MAX_COMPETITORS) return;

        const index = competitorInputs.length;
        const competitorDiv = document.createElement('div');
        competitorDiv.className = 'competitor-item glass';
        competitorDiv.innerHTML = `
            <input type="text" placeholder="Enter competitor name..." maxlength="100" data-index="${index}">
            <button type="button" class="btn-remove-competitor" data-index="${index}" ${index === 0 ? 'disabled' : ''}>×</button>
        `;

        elements.competitorsList.appendChild(competitorDiv);
        const input = competitorDiv.querySelector('input');
        competitorDiv.querySelector('button').addEventListener('click', () => removeCompetitor(index));
        input.addEventListener('input', validateForm);

        competitorInputs.push({ element: input, container: competitorDiv });
        validateForm();
    }

    function removeCompetitor(index) {
        if (competitorInputs.length <= 1) return;
        const item = competitorInputs[index];
        if (item) {
            item.container.remove();
            competitorInputs.splice(index, 1);
            competitorInputs.forEach((it, i) => {
                it.element.dataset.index = i;
                it.container.querySelector('button').dataset.index = i;
            });
            validateForm();
        }
    }

    function getCompetitorNames() {
        return competitorInputs.map(it => it.element.value.trim()).filter(n => n.length > 0);
    }

    function updateCharCount() {
        const count = elements.companyInput.value.length;
        elements.companyCharCount.textContent = count;
        elements.companyCharCount.style.color = count > 90 ? 'var(--warning)' : 'var(--text-muted)';
    }

    function validateForm() {
        const company = elements.companyInput.value.trim();
        elements.analyzeBtn.disabled = company.length === 0;
    }

    async function checkServiceHealth() {
        try {
            const resp = await fetch('/api/v1/analyze/status');
            const res = await resp.json();
            if (res.success) {
                const diag = res.data.diagnostics || {};
                const isHealthy = res.data.status === 'healthy';
                const dot = elements.navStatus.querySelector('.status-dot');
                const txt = elements.navStatus.querySelector('.status-text');
                dot.className = `status-dot ${isHealthy ? 'healthy' : 'degraded'}`;
                txt.textContent = isHealthy ? 'Strategic Systems Online' : 'System Degraded';
            }
        } catch (e) { console.error('Health check failed', e); }
    }

    async function handleSubmit() {
        const company = elements.companyInput.value.trim();
        const competitors = getCompetitorNames();
        const industry = elements.industryInput.value.trim() || null;

        if (competitors.length < 1) {
            alert('Please add at least one competitor for analysis.');
            return;
        }

        showLoadingSection();
        setLoading(true);

        try {
            const resp = await fetch('/api/v1/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ company, competitors, industry })
            });
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.error || 'Failed to start analysis');

            if (data.analysis_id) {
                currentAnalysisId = data.analysis_id;
                socket.emit('join', { analysis_id: data.analysis_id });
            } else {
                renderResults(data.data);
                showResultsSection();
            }
        } catch (e) {
            showError(e.message);
            showErrorSection();
        } finally {
            setLoading(false);
        }
    }

    function handleAnalysisUpdate(data) {
        if (data.type === 'step') {
            const stepMap = { 'search': 1, 'processing': 2, 'analysis': 3, 'finalizing': 4 };
            updateProgress(stepMap[data.step_name] || 1, data.message, data.details?.progress);
        } else if (data.type === 'complete') {
            currentAnalysis = data.result;
            setTimeout(() => {
                renderResults(data.result);
                showResultsSection();
            }, 500);
        } else if (data.type === 'error') {
            showError(data.error);
            showErrorSection();
        }
    }

    function updateProgress(step, message, percent) {
        elements.progressFill.style.width = `${percent || step * 25}%`;
        elements.steps.forEach((el, i) => {
            el.classList.toggle('active', i === step - 1);
            el.classList.toggle('completed', i < step - 1);
        });
        if (message) elements.steps[step-1].querySelector('.step-text').textContent = message;
    }

    function setLoading(isLoading) {
        elements.analyzeBtn.disabled = isLoading;
        elements.analyzeBtn.innerHTML = isLoading ? '<div class="spinner-small"></div> Processing Intelligence...' : 'Generate Executive Report';
    }

    function showResultsSection() {
        elements.inputSection.hidden = true; elements.loadingSection.hidden = true;
        elements.errorSection.hidden = true; elements.resultsSection.hidden = false;
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    function showErrorSection() {
        elements.inputSection.hidden = true; elements.loadingSection.hidden = true;
        elements.errorSection.hidden = false; elements.resultsSection.hidden = true;
    }

    function showLoadingSection() {
        elements.inputSection.hidden = true; elements.loadingSection.hidden = false;
        elements.errorSection.hidden = true; elements.resultsSection.hidden = true;
        elements.progressFill.style.width = '0%';
    }

    function renderResults(data) {
        const { company, analysis, mode } = data;
        const report = analysis || data;
        
        elements.resultsSubtitle.innerHTML = `Strategic Audit Performance: <span class="badge ${mode === 'virtual_knowledge' ? 'badge-warning' : 'badge-primary'}">${mode || 'Real-time'}</span>`;
        elements.companyName.textContent = report.company_overview?.name || company;
        document.querySelector('.summary-text').textContent = report.company_overview?.summary || '';
        
        elements.companyStrengths.innerHTML = (report.company_overview?.strengths || []).map(s => `<li>${escapeHtml(s)}</li>`).join('');
        elements.companyWeaknesses.innerHTML = (report.company_overview?.weaknesses || []).map(w => `<li>${escapeHtml(w)}</li>`).join('');

        // Competitors
        elements.competitorsGrid.innerHTML = (report.competitors || []).map((c, i) => `
            <div class="competitor-card glass" style="animation-delay: ${i * 100}ms">
                <div class="competitor-header">
                    <h3>${escapeHtml(c.name)}</h3>
                    <span class="badge threat-${c.threat_level?.toLowerCase()}">${c.threat_level || 'Medium'} Threat</span>
                </div>
                <p class="competitor-summary">${escapeHtml(c.summary)}</p>
                <div class="competitor-section">
                    <h4>Strategic Position</h4>
                    <span class="badge badge-primary">${escapeHtml(c.market_position)}</span>
                </div>
            </div>
        `).join('');

        // SWOT
        const swot = report.swot || {};
        ['strengths', 'weaknesses', 'opportunities', 'threats'].forEach(s => {
            const list = swot[s] || [];
            document.getElementById(`swot-${s}`).innerHTML = list.map(it => `<li>${escapeHtml(it)}</li>`).join('');
        });

        // Market Opps
        elements.marketOpportunities.innerHTML = (report.market_opportunities || []).map((o, i) => `
            <div class="opportunity-item glass" style="animation-delay: ${i * 50}ms">
                <div class="opportunity-number">${i+1}</div>
                <div class="opportunity-text">${escapeHtml(o)}</div>
            </div>
        `).join('');

        elements.strategyText.textContent = report.recommended_strategy || '';
        elements.quickwinsChecklist.innerHTML = (report.quick_wins || []).map((w, i) => `
            <div class="quickwin-item glass" style="animation-delay: ${i * 100}ms">
                <div class="quickwin-checkbox"></div>
                <div class="quickwin-text">${escapeHtml(w)}</div>
            </div>
        `).join('');

        document.querySelectorAll('.quickwin-item').forEach(item => {
            item.addEventListener('click', () => {
                item.classList.toggle('checked');
            });
        });

        elements.reportTimestamp.textContent = `Audit Timestamp: ${new Date().toLocaleString()}`;
    }

    function resetToNewAnalysis() {
        currentAnalysis = null; currentAnalysisId = null;
        elements.companyInput.value = '';
        elements.industryInput.value = '';
        elements.competitorsList.innerHTML = '';
        competitorInputs = [];
        addCompetitor();
        showInputSection();
    }

    function loadDemoData() {
        const demoData = {
            company: "SpaceX",
            mode: "portfolio_demo",
            analysis: {
                company_overview: {
                    name: "SpaceX",
                    summary: "Space Exploration Technologies Corp. is an American aerospace manufacturer and space transport services company known for revolutionizing space technology and travel.",
                    strengths: ["Reusable rocket technology (Falcon 9/Heavy)", "Vertical integration", "High launch cadence", "Starlink subsidiary"],
                    weaknesses: ["High dependency on government contracts", "Safety concerns with rapidly iterated prototypes", "Public relations volatility"]
                },
                competitors: [
                    {
                        name: "Blue Origin",
                        summary: "Private aerospace manufacturer and sub-orbital spaceflight services company owned by Jeff Bezos.",
                        threat_level: "High",
                        market_position: "Premium Sub-orbital / Upcoming Orbital",
                        strengths: ["Strong funding", "New Glenn orbital vehicle"],
                        weaknesses: ["Slow iteration cycle", "Limited orbital experience"]
                    },
                    {
                        name: "United Launch Alliance (ULA)",
                        summary: "Joint venture of Lockheed Martin Space Systems and Boeing Defense, Space & Security.",
                        threat_level: "Medium",
                        market_position: "Legacy / Reliable Heavy Lift",
                        strengths: ["100% mission success rate", "Strong government ties"],
                        weaknesses: ["High cost structure", "Dependency on Russian engines for legacy Vulcan"]
                    }
                ],
                swot: {
                    strengths: ["Lower launch costs through reusability", "Strong brand equity", "Proprietary launch infrastructure"],
                    weaknesses: ["Burn rate on Starship development", "Regulatory hurdles (FAA)"],
                    opportunities: ["Commercial lunar payload services", "Intercontinental point-to-point travel", "Starshield government variant"],
                    threats: ["Emerging Chinese state-owned aerospace", "Sustainability and space debris regulations"]
                },
                market_opportunities: [
                    "Direct-to-cell satellite communication",
                    "Asteroid mining logistics",
                    "Private orbital research stations"
                ],
                recommended_strategy: "Maintain first-mover advantage in reusability while aggressively scaling Starlink as a cash cow to fund Starship colonization efforts. Focus on diplomatic lobbying to minimize regulatory delays.",
                quick_wins: [
                    "Scale Starlink V2 Mini deployments",
                    "Optimize Falcon 9 turnaround time further",
                    "Finalize Raptor 3 engine vacuum performance"
                ]
            }
        };

        showLoadingSection();
        updateProgress(1, "Accessing Demo Repository", 25);
        
        setTimeout(() => updateProgress(2, "Simulating Neural Synthesis", 50), 600);
        setTimeout(() => updateProgress(3, "Generating Strategic Insights", 75), 1200);
        setTimeout(() => {
            renderResults(demoData);
            showResultsSection();
        }, 1800);
    }

    function showError(msg) { elements.errorMessage.textContent = msg; }
    function escapeHtml(t) { const d = document.createElement('div'); d.textContent = t; return d.innerHTML; }

    function exportReport() {
        alert('Export logic would trigger a PDF/Text download here.');
    }
});
