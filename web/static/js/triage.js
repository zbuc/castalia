// Triage Page JavaScript
// Assumes pageData object is available with: finding, suggestion, etc.

// Global state
let selectedDecision = null;
let startTime = Date.now();
let bulkAffectedFindingIds = [];

// ===== Initialization Functions =====

function initializeLayers() {
    if (!pageData.finding || !pageData.finding.lambda_layers) return;

    try {
        const layers = JSON.parse(pageData.finding.lambda_layers);
        const container = document.getElementById(`layers-content-${pageData.finding.id}`);

        if (!container || !layers || layers.length === 0) return;

        layers.forEach(layerArn => {
            const layerDiv = document.createElement('div');
            layerDiv.className = 'layer-item';

            // Parse layer ARN: arn:aws:lambda:region:account:layer:name:version
            const parts = layerArn.split(':');
            const layerName = parts[6] || 'Unknown';
            const layerVersion = parts[7] || 'Unknown';

            layerDiv.innerHTML = `
                <div>
                    <span class="layer-name">${layerName}</span>
                    <span class="layer-version">v${layerVersion}</span>
                </div>
                <div style="color: #858585; font-size: 10px; margin-top: 4px;">${layerArn}</div>
            `;

            container.appendChild(layerDiv);
        });
    } catch (e) {
        console.error('Error parsing Lambda layers:', e);
    }
}

function initializeSuggestion() {
    if (!pageData.suggestion) return;

    // Pre-select suggested decision
    const suggestedDecision = pageData.suggestion.suggested_decision;
    selectDecision(suggestedDecision);

    // Pre-fill rationale
    const rationaleInput = document.getElementById('rationale-input');
    if (rationaleInput) {
        rationaleInput.value = pageData.suggestion.suggested_rationale;
    }

    // Add visual indicator to suggested button
    const suggestedBtn = document.querySelector(`[data-decision="${suggestedDecision}"]`);
    if (suggestedBtn) {
        suggestedBtn.classList.add('suggested');
    }
}

// ===== Keyboard Help =====

function toggleKeyboardHelp() {
    const helpPanel = document.getElementById('keyboard-help');
    const isCollapsed = helpPanel.classList.toggle('collapsed');
    localStorage.setItem('keyboardHelpCollapsed', isCollapsed);
}

function restoreKeyboardHelpState() {
    const helpPanel = document.getElementById('keyboard-help');
    const isCollapsed = localStorage.getItem('keyboardHelpCollapsed') === 'true';
    if (isCollapsed) {
        helpPanel.classList.add('collapsed');
    }
}

// ===== Decision Selection =====

function selectDecision(decision) {
    selectedDecision = decision;

    // Update UI
    document.querySelectorAll('.decision-btn').forEach(btn => {
        btn.classList.remove('selected');
    });
    const selectedBtn = document.querySelector(`[data-decision="${decision}"]`);
    if (selectedBtn) {
        selectedBtn.classList.add('selected');
    }

    // Show/hide ticket button based on decision
    const ticketBtn = document.getElementById('create-ticket-btn');
    if (ticketBtn) {
        if (decision === 'relevant') {
            checkExistingTicket();
        } else {
            ticketBtn.style.display = 'none';
        }
    }

    // Enable submit if rationale exists
    updateSubmitButton();
}

function useTemplate(text) {
    const rationaleInput = document.getElementById('rationale-input');
    if (rationaleInput) {
        rationaleInput.value = text;
        updateSubmitButton();
    }
}

function updateSubmitButton() {
    const hasDecision = selectedDecision !== null;
    const rationaleInput = document.getElementById('rationale-input');
    const hasRationale = rationaleInput && rationaleInput.value.trim().length > 0;
    const submitBtn = document.getElementById('submit-btn');

    if (submitBtn) {
        submitBtn.disabled = !hasDecision || (selectedDecision !== 'relevant' && !hasRationale);
    }
}

// ===== Submit Decision =====

// ===== Load Next Finding (SPA-style navigation) =====

function loadNextFinding(skip = false) {
    const url = skip ? '/?skip=true' : '/';

    fetch(url)
        .then(r => r.text())
        .then(html => {
            // Parse the HTML response
            const parser = new DOMParser();
            const doc = parser.parseFromString(html, 'text/html');

            // Replace the main content
            const newContent = doc.querySelector('body');
            if (newContent) {
                // Preserve the body but replace its content
                document.body.innerHTML = newContent.innerHTML;

                // Re-run initialization scripts
                if (typeof initializeLayers === 'function') initializeLayers();
                if (typeof initializeSuggestion === 'function') initializeSuggestion();
                if (typeof restoreKeyboardHelpState === 'function') restoreKeyboardHelpState();

                // Re-setup sticky tooltips
                setupStickyTooltip('.layers-link', '.layers-tooltip');

                // Update page data from new page
                if (window.pageData && window.pageData.finding) {
                    const newUrl = `/?finding_id=${encodeURIComponent(window.pageData.finding.id)}`;
                    window.history.pushState({}, '', newUrl);
                }
            }
        })
        .catch(err => {
            console.error('Error loading next finding:', err);
            // Fallback to full reload on error
            window.location.reload();
        });
}

function submitDecision() {
    if (!selectedDecision) {
        alert('Please select a decision');
        return;
    }

    const rationaleInput = document.getElementById('rationale-input');
    const rationale = rationaleInput ? rationaleInput.value.trim() : '';

    if (!rationale && selectedDecision !== 'relevant') {
        alert('Please provide a rationale');
        return;
    }

    const timeSpent = Math.floor((Date.now() - startTime) / 1000);

    fetch('/submit_decision', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            finding_id: pageData.finding.id,
            decision: selectedDecision,
            rationale: rationale,
            time_spent: timeSpent
        })
    })
    .then(r => r.json())
    .then(data => {
        // If decision was "relevant" and Jira is configured, offer ticket options
        if (selectedDecision === 'relevant' && pageData.jiraConfigured) {
            showTicketOptionsPrompt('single');
        } else {
            // Load next finding without page reload
            loadNextFinding();
        }
    })
    .catch(err => {
        console.error('Error submitting decision:', err);
        alert('Error submitting decision. Please try again.');
    });
}

// ===== Bulk Apply =====

function showBulkOptions() {
    if (!selectedDecision) {
        alert('Please select a decision first');
        return;
    }

    const rationaleInput = document.getElementById('rationale-input');
    const rationale = rationaleInput ? rationaleInput.value.trim() : '';

    if (!rationale && selectedDecision !== 'relevant') {
        alert('Please provide a rationale');
        return;
    }

    const bulkOptions = document.getElementById('bulk-options');
    if (bulkOptions) {
        bulkOptions.style.display = 'block';
        updateBulkPreview();
    }
}

function updateBulkPreview() {
    const patternTypeInput = document.querySelector('input[name="pattern_type"]:checked');
    if (!patternTypeInput) return;

    const patternType = patternTypeInput.value;
    const bulkPreview = document.getElementById('bulk-preview');

    if (bulkPreview) {
        bulkPreview.innerHTML = '<div style="color: #858585;">Loading...</div>';
    }

    fetch('/bulk_preview', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            pattern_type: patternType,
            cve_id: pageData.finding.cve_id,
            package_name: pageData.finding.package_name,
            package_version: pageData.finding.package_version,
            resource_type: pageData.finding.resource_type,
            source_lambda_layer_arn: pageData.finding.source_lambda_layer_arn
        })
    })
    .then(r => r.json())
    .then(data => {
        // Build tooltip with finding details
        let tooltipHtml = '';
        if (data.findings && data.findings.length > 0) {
            tooltipHtml = '<div class="findings-tooltip">';
            tooltipHtml += '<div class="findings-tooltip-header">Affected Findings (click to open)</div>';

            data.findings.forEach(f => {
                const cve = f.cve_id || 'No CVE';
                const pkg = f.package_name || 'Unknown';
                const version = f.package_version || '';
                const resourceId = f.resource_id || '';
                const severity = f.severity || '';

                const displayResourceId = resourceId.length > 40
                    ? resourceId.substring(0, 37) + '...'
                    : resourceId;

                tooltipHtml += `
                    <div class="findings-tooltip-item">
                        <a href="/?finding_id=${encodeURIComponent(f.id)}" target="_blank" rel="noopener noreferrer">
                            <div style="font-weight: bold; color: #4ec9b0;">${cve} <span style="color: #858585;">|</span> ${severity}</div>
                            <div style="margin-top: 2px;">${pkg} ${version}</div>
                            <div style="color: #858585; margin-top: 2px; font-size: 10px;">${displayResourceId}</div>
                        </a>
                    </div>
                `;
            });

            if (data.total > data.findings.length) {
                tooltipHtml += `<div class="findings-tooltip-footer">Showing first ${data.findings.length} of ${data.total} findings</div>`;
            }

            tooltipHtml += '</div>';
        }

        // Build preview HTML
        let html = `<div style="color: #4ec9b0; font-weight: bold;">`;
        html += `<span class="findings-tooltip-trigger">${data.total} findings will be affected${tooltipHtml}</span>`;
        html += `</div>`;

        if (data.breakdown && data.breakdown.length > 0) {
            html += '<div style="margin-top: 6px; color: #858585;">';
            data.breakdown.forEach(b => {
                html += `<div>• ${b.resource_type}: ${b.count}</div>`;
            });
            html += '</div>';
        }

        if (bulkPreview) {
            bulkPreview.innerHTML = html;
        }

        const bulkCount = document.getElementById('bulk-count');
        if (bulkCount) {
            bulkCount.textContent = data.total;
        }

        setupStickyTooltip('.findings-tooltip-trigger', '.findings-tooltip');

        const bulkApplyBtn = document.getElementById('bulk-apply-btn');
        if (bulkApplyBtn) {
            bulkApplyBtn.disabled = data.total === 0;
        }
    })
    .catch(err => {
        console.error('Error loading bulk preview:', err);
        if (bulkPreview) {
            bulkPreview.innerHTML = '<div style="color: #f14c4c;">Error loading preview</div>';
        }
    });
}

function hideBulkOptions() {
    const bulkOptions = document.getElementById('bulk-options');
    if (bulkOptions) {
        bulkOptions.style.display = 'none';
    }
}

function executeBulkApply() {
    const patternTypeInput = document.querySelector('input[name="pattern_type"]:checked');
    if (!patternTypeInput) return;

    const patternType = patternTypeInput.value;
    const rationaleInput = document.getElementById('rationale-input');
    const rationale = rationaleInput ? rationaleInput.value.trim() : '';
    const bulkCountElement = document.getElementById('bulk-count');
    const count = bulkCountElement ? bulkCountElement.textContent : '0';

    if (!confirm(`Apply ${selectedDecision.toUpperCase()} to ${count} findings?\n\nThis will triage multiple findings at once.`)) {
        return;
    }

    const bulkApplyBtn = document.getElementById('bulk-apply-btn');
    if (bulkApplyBtn) {
        bulkApplyBtn.disabled = true;
        bulkApplyBtn.textContent = 'Applying...';
    }

    fetch('/bulk_action', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            pattern_type: patternType,
            cve_id: pageData.finding.cve_id,
            package_name: pageData.finding.package_name,
            package_version: pageData.finding.package_version,
            resource_type: pageData.finding.resource_type,
            source_lambda_layer_arn: pageData.finding.source_lambda_layer_arn,
            decision: selectedDecision,
            rationale: rationale
        })
    })
    .then(r => r.json())
    .then(data => {
        // Store finding IDs for potential ticket creation
        bulkAffectedFindingIds = data.finding_ids || [];

        let msg = `✅ Applied to ${data.count} similar findings`;
        if (data.resources && data.resources.length > 0) {
            msg += '\n\nFirst few resources:\n' + data.resources.slice(0, 5).join('\n');
        }
        alert(msg);

        // If decision was "relevant", offer ticket options
        if (selectedDecision === 'relevant' && bulkAffectedFindingIds.length > 0 && pageData.jiraConfigured) {
            hideBulkOptions(); // Hide the bulk options panel
            showTicketOptionsPrompt('bulk');
            return; // Don't reload yet
        }

        window.location.reload();
    })
    .catch(err => {
        console.error('Error applying bulk decision:', err);
        alert('Error applying bulk decision');
        if (bulkApplyBtn) {
            bulkApplyBtn.disabled = false;
            bulkApplyBtn.textContent = 'Apply to All';
        }
    });
}

// ===== Jira Integration =====

function checkExistingTicket() {
    if (!pageData.finding) return;

    fetch(`/check_ticket?finding_id=${encodeURIComponent(pageData.finding.id)}`)
        .then(r => r.json())
        .then(data => {
            const ticketBtn = document.getElementById('create-ticket-btn');
            if (!ticketBtn) return;

            if (data.has_ticket) {
                ticketBtn.style.display = 'none';
            } else {
                ticketBtn.style.display = 'inline-block';
            }
        })
        .catch(err => console.error('Error checking ticket:', err));
}

function createTicket(isBulk = false) {
    const findingIds = isBulk && bulkAffectedFindingIds.length > 0
        ? bulkAffectedFindingIds
        : [pageData.finding.id];

    const ticketBtn = document.getElementById('create-ticket-btn');
    if (ticketBtn) {
        ticketBtn.disabled = true;
        ticketBtn.textContent = 'Creating...';
    }

    fetch('/create_jira_ticket', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            finding_ids: findingIds,
            bulk: isBulk
        })
    })
    .then(r => r.json())
    .then(data => {
        if (data.success) {
            alert(`Ticket created: ${data.ticket_key}\n${data.ticket_url}`);
            if (ticketBtn) {
                ticketBtn.style.display = 'none';
            }
        } else {
            alert(`Error: ${data.error}`);
            if (ticketBtn) {
                ticketBtn.disabled = false;
                ticketBtn.textContent = isBulk ? 'Create Bulk Ticket' : 'Create Ticket';
            }
        }
    })
    .catch(err => {
        console.error('Error creating ticket:', err);
        alert('Error creating ticket');
        if (ticketBtn) {
            ticketBtn.disabled = false;
            ticketBtn.textContent = isBulk ? 'Create Bulk Ticket' : 'Create Ticket';
        }
    });
}

// ===== SSE Logs =====

function toggleSSELogs() {
    const container = document.getElementById('sse-logs-container');
    if (container) {
        container.classList.toggle('minimized');
    }
}

function clearSSELogs() {
    const content = document.getElementById('sse-logs-content');
    if (content) {
        content.innerHTML = '';
    }
}

function addSSELog(message, type = 'info') {
    const content = document.getElementById('sse-logs-content');
    if (!content) return;

    const entry = document.createElement('div');
    entry.className = `sse-log-entry ${type}`;

    const timestamp = new Date().toLocaleTimeString();
    entry.innerHTML = `
        <span class="sse-log-timestamp">${timestamp}</span>
        <span class="sse-log-message">${message}</span>
    `;

    content.appendChild(entry);
    content.scrollTop = content.scrollHeight;
}

function initSSELogs() {
    const evtSource = new EventSource('/jira_events');

    evtSource.onmessage = function(event) {
        try {
            const data = JSON.parse(event.data);
            const type = data.type || 'info';
            addSSELog(data.message, type);
        } catch (e) {
            addSSELog(event.data, 'info');
        }
    };

    evtSource.onerror = function(err) {
        console.error('SSE Error:', err);
        evtSource.close();
    };
}

// ===== Tooltip Utilities =====

function setupStickyTooltip(triggerSelector, tooltipSelector) {
    const triggers = document.querySelectorAll(triggerSelector);

    triggers.forEach(trigger => {
        const tooltip = trigger.querySelector(tooltipSelector);
        if (!tooltip) return;

        let isTooltipHovered = false;
        let isTriggerHovered = false;

        trigger.addEventListener('mouseenter', () => {
            isTriggerHovered = true;
            tooltip.classList.add('visible');
        });

        trigger.addEventListener('mouseleave', () => {
            isTriggerHovered = false;
            setTimeout(() => {
                if (!isTooltipHovered && !isTriggerHovered) {
                    tooltip.classList.remove('visible');
                }
            }, 100);
        });

        tooltip.addEventListener('mouseenter', () => {
            isTooltipHovered = true;
        });

        tooltip.addEventListener('mouseleave', () => {
            isTooltipHovered = false;
            setTimeout(() => {
                if (!isTriggerHovered && !isTooltipHovered) {
                    tooltip.classList.remove('visible');
                }
            }, 100);
        });
    });
}

// ===== Keyboard Shortcuts =====

document.addEventListener('keydown', (e) => {
    // Ignore if typing in input/textarea
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') {
        return;
    }

    switch(e.key) {
        case '1':
            selectDecision('relevant');
            break;
        case '2':
            selectDecision('irrelevant');
            break;
        case '3':
            selectDecision('mitigated');
            break;
        case 'Enter':
            e.preventDefault();
            submitDecision();
            break;
        case 'n':
        case 'N':
        case 'Tab':
            e.preventDefault();
            window.location.href = '/?skip=true';
            break;
        case 'b':
        case 'B':
            if (e.ctrlKey || e.metaKey) {
                e.preventDefault();
                showBulkOptions();
            }
            break;
        case '?':
            e.preventDefault();
            toggleKeyboardHelp();
            break;
    }
});

// ===== Page Load Initialization =====

document.addEventListener('DOMContentLoaded', () => {
    initializeLayers();
    initializeSuggestion();
    restoreKeyboardHelpState();
    setupStickyTooltip('.layers-link', '.layers-tooltip');

    // Initialize SSE if Jira is configured
    if (pageData.jiraConfigured) {
        initSSELogs();
    }

    // Focus on rationale input
    const rationaleInput = document.getElementById('rationale-input');
    if (rationaleInput && !pageData.suggestion) {
        rationaleInput.focus();
    }
});
// ===== Export Training Data =====

function exportTrainingData() {
    fetch('/export_training_data')
    .then(r => r.json())
    .then(data => {
        alert(`Exported ${data.count} labeled examples to ${data.file}`);
    });
}

// ===== Ticket Modal Functions =====

function showTicketModal() {
    document.getElementById('ticket-modal').style.display = 'flex';
    updateTicketPreview();
}

function toggleTicketPreview() {
    const preview = document.getElementById('ticket-preview');
    const icon = document.getElementById('preview-toggle-icon');
    const btn = document.querySelector('.preview-toggle-btn');

    if (preview.style.display === 'none') {
        preview.style.display = 'block';
        icon.classList.add('open');
        btn.innerHTML = '<span id="preview-toggle-icon" class="open">▶</span> Hide Ticket Preview';
        updateTicketPreview();
    } else {
        preview.style.display = 'none';
        icon.classList.remove('open');
        btn.innerHTML = '<span id="preview-toggle-icon">▶</span> Show Ticket Preview';
    }
}

function updateTicketPreview() {
    if (!pageData.finding) return;

    const finding = pageData.finding;
    const remediationSteps = document.getElementById('remediation-steps').value;

    // Update summary
    const summary = `${finding.cve_id || 'Vulnerability'} in ${finding.package_name} ${finding.package_version}`;
    document.getElementById('preview-summary').textContent = summary;

    // Update severity
    const severityBadge = `${finding.severity} (Score: ${finding.inspector_score})`;
    document.getElementById('preview-severity').textContent = severityBadge;

    // Update package
    const packageInfo = `${finding.package_name} ${finding.package_version} → ${finding.fixed_version || 'N/A'}`;
    document.getElementById('preview-package').textContent = packageInfo;

    // Update resource
    const resourceId = finding.resource_id.split(':').pop() || finding.resource_id;
    document.getElementById('preview-resource').textContent = `${finding.resource_type}: ${resourceId}`;

    // Build description
    let description = `## Vulnerability Details\n\n`;
    description += `**CVE ID:** ${finding.cve_id || 'N/A'}\n`;
    description += `**Package:** ${finding.package_name} ${finding.package_version}\n`;
    description += `**Fixed Version:** ${finding.fixed_version || 'N/A'}\n`;
    description += `**Severity:** ${finding.severity}\n`;
    description += `**Inspector Score:** ${finding.inspector_score}\n\n`;

    if (finding.description) {
        description += `## Description\n\n${finding.description}\n\n`;
    }

    description += `## Affected Resource\n\n`;
    description += `**Type:** ${finding.resource_type}\n`;
    description += `**ID:** ${finding.resource_id}\n\n`;

    if (remediationSteps) {
        description += `## Remediation Steps\n\n${remediationSteps}\n\n`;
    }

    description += `## Additional Information\n\n`;
    description += `**Finding ID:** ${finding.id}\n`;
    if (finding.file_path) {
        description += `**File Path:** ${finding.file_path}\n`;
    }

    document.getElementById('preview-description').textContent = description;
}

function closeTicketModal() {
    document.getElementById('ticket-modal').style.display = 'none';
    document.getElementById('remediation-steps').value = '';

    // Reset preview to closed state
    const preview = document.getElementById('ticket-preview');
    const btn = document.querySelector('.preview-toggle-btn');
    if (preview && preview.style.display === 'block') {
        preview.style.display = 'none';
        btn.innerHTML = '<span id="preview-toggle-icon">▶</span> Show Ticket Preview';
    }
}

async function generateRemediationSuggestion() {
    const btn = document.getElementById('suggest-btn');
    const textarea = document.getElementById('remediation-steps');

    btn.disabled = true;
    btn.textContent = '⏳ Generating...';

    try {
        const response = await fetch('/generate_remediation', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({finding_id: pageData.finding.id})
        });

        const data = await response.json();
        textarea.value = data.remediation;
        updateTicketPreview(); // Update preview with new remediation steps
    } catch (error) {
        console.error('Error generating remediation:', error);
        alert('Failed to generate remediation suggestion');
    } finally {
        btn.disabled = false;
        btn.textContent = '✨ Generate Suggestion';
    }
}

// ===== Bulk Ticket Modal Functions =====

async function generateBulkRemediationSuggestion() {
    const btn = document.getElementById('bulk-suggest-btn');
    const textarea = document.getElementById('bulk-remediation-steps');

    if (!pageData.finding) return;

    btn.disabled = true;
    btn.textContent = '⏳ Generating...';

    try {
        const response = await fetch('/generate_remediation', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                finding_id: pageData.finding.id,
                is_bulk: true,
                pattern_type: document.querySelector('input[name="pattern_type"]:checked')?.value
            })
        });

        const data = await response.json();
        textarea.value = data.remediation;
        updateBulkTicketPreview(); // Update preview with new remediation steps
    } catch (error) {
        console.error('Error generating bulk remediation:', error);
        alert('Failed to generate remediation suggestion');
    } finally {
        btn.disabled = false;
        btn.textContent = '✨ Generate Suggestion';
    }
}

function showBulkTicketModal() {
    const count = bulkAffectedFindingIds.length;
    document.getElementById('bulk-ticket-modal-title').textContent =
        `Create Tickets for ${count} Finding${count > 1 ? 's' : ''}`;
    document.getElementById('bulk-ticket-modal').style.display = 'flex';
    updateBulkTicketPreview();
}

function toggleBulkTicketPreview() {
    const preview = document.getElementById('bulk-ticket-preview');
    const icon = document.getElementById('bulk-preview-toggle-icon');
    const btn = document.querySelectorAll('.preview-toggle-btn')[1]; // Second toggle button

    if (preview.style.display === 'none') {
        preview.style.display = 'block';
        icon.classList.add('open');
        btn.innerHTML = '<span id="bulk-preview-toggle-icon" class="open">▶</span> Hide Ticket Preview';
        updateBulkTicketPreview();
    } else {
        preview.style.display = 'none';
        icon.classList.remove('open');
        btn.innerHTML = '<span id="bulk-preview-toggle-icon">▶</span> Show Ticket Preview';
    }
}

function updateBulkTicketPreview() {
    if (!pageData.finding || bulkAffectedFindingIds.length === 0) return;

    const finding = pageData.finding;
    const mode = document.querySelector('input[name="bulk-mode"]:checked')?.value || 'individual';
    const remediationSteps = document.getElementById('bulk-remediation-steps')?.value || '';
    const count = bulkAffectedFindingIds.length;

    // Update mode
    const modeText = mode === 'individual'
        ? `Individual tickets (${count} separate tickets)`
        : `Single bulk ticket (1 ticket covering all ${count} findings)`;
    document.getElementById('bulk-preview-mode').textContent = modeText;

    // Update count
    document.getElementById('bulk-preview-count').textContent = `${count} findings`;

    // Update summary example
    const summary = `${finding.cve_id || 'Vulnerability'} in ${finding.package_name} ${finding.package_version}`;
    document.getElementById('bulk-preview-summary').textContent = summary;

    // Update common details
    let commonDetails = `**CVE:** ${finding.cve_id || 'N/A'}\n`;
    commonDetails += `**Package:** ${finding.package_name} ${finding.package_version}\n`;
    commonDetails += `**Fixed Version:** ${finding.fixed_version || 'N/A'}\n`;
    commonDetails += `**Severity:** ${finding.severity}\n`;
    commonDetails += `**Resource Type:** ${finding.resource_type}`;
    document.getElementById('bulk-preview-common').textContent = commonDetails;

    // Build description template
    let description = '';
    if (mode === 'single_bulk') {
        description = `## Bulk Vulnerability Remediation\n\n`;
        description += `This ticket covers ${count} findings with the following common characteristics:\n\n`;
        description += `${commonDetails}\n\n`;
        description += `## Affected Resources\n\n`;
        description += `${count} resources affected (list will be included in ticket)\n\n`;
    } else {
        description = `## Vulnerability Details\n\n`;
        description += `${commonDetails}\n\n`;
        description += `## Affected Resource\n\n`;
        description += `**Type:** ${finding.resource_type}\n`;
        description += `**ID:** [Will vary per ticket]\n\n`;
    }

    if (remediationSteps) {
        description += `## Remediation Steps\n\n${remediationSteps}\n\n`;
    }

    description += `## Additional Information\n\n`;
    description += `Finding IDs: [Will be included in ticket]`;

    document.getElementById('bulk-preview-description').textContent = description;
}

function closeBulkTicketModal() {
    document.getElementById('bulk-ticket-modal').style.display = 'none';
    document.getElementById('bulk-remediation-steps').value = '';

    // Reset preview to closed state
    const preview = document.getElementById('bulk-ticket-preview');
    const btns = document.querySelectorAll('.preview-toggle-btn');
    if (preview && preview.style.display === 'block' && btns.length > 1) {
        preview.style.display = 'none';
        btns[1].innerHTML = '<span id="bulk-preview-toggle-icon">▶</span> Show Ticket Preview';
    }
}

async function createBulkTickets() {
    const mode = document.querySelector('input[name="bulk-mode"]:checked').value;
    const remediationSteps = document.getElementById('bulk-remediation-steps').value.trim();

    if (!remediationSteps) {
        alert('Please provide remediation steps');
        return;
    }

    const ticketData = {
        finding_ids: bulkAffectedFindingIds,
        remediation_steps: remediationSteps,
        mode: mode
    };

    closeBulkTicketModal();
    toggleLogPanel(); // Show log panel

    try {
        const response = await fetch('/bulk_create_tickets', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(ticketData)
        });

        const result = await response.json();

        if (result.success) {
            alert(`✅ Successfully created ${result.tickets_created} ticket(s)!`);
        } else {
            alert(`❌ Failed to create tickets: ${result.error}`);
        }
    } catch (error) {
        console.error('Error creating bulk tickets:', error);
        alert('Failed to create tickets');
    }
}

// ===== Log Panel Functions =====

function toggleLogPanel() {
    const panel = document.getElementById('log-panel');
    const isVisible = panel.classList.contains('visible');

    if (isVisible) {
        panel.classList.remove('visible');
    } else {
        panel.classList.add('visible');
        // Scroll to bottom when opening
        const body = document.getElementById('log-panel-body');
        if (body) {
            body.scrollTop = body.scrollHeight;
        }
    }
}

// ===== Link to Existing Ticket =====

function showTicketOptionsPrompt(mode) {
    // Create a custom dialog with two options
    const count = mode === 'bulk' ? bulkAffectedFindingIds.length : 1;
    const message = `Ticket Options for ${count} finding${count > 1 ? 's' : ''}:\n\nWhat would you like to do?`;

    // Use a custom prompt implementation
    const choice = prompt(`${message}\n\nEnter 1 to Create New Ticket\nEnter 2 to Link to Existing Ticket\nEnter 0 to Skip`);

    if (choice === '1') {
        // Create new ticket
        if (mode === 'bulk') {
            showBulkTicketModal();
        } else {
            showTicketModal();
        }
    } else if (choice === '2') {
        // Link to existing ticket
        if (mode === 'bulk') {
            showBulkLinkTicketModal();
        } else {
            showLinkTicketModal();
        }
    } else {
        // Skip or cancel - reload page
        window.location.reload();
    }
}

function showLinkTicketModal() {
    document.getElementById('link-ticket-modal').style.display = 'flex';
    document.getElementById('existing-ticket-id').value = '';
    document.getElementById('ticket-validation-status').style.display = 'none';
    document.getElementById('existing-ticket-preview-section').style.display = 'none';
    document.getElementById('link-ticket-btn').disabled = true;

    // Update finding preview
    if (pageData.finding) {
        const preview = `${pageData.finding.cve_id} - ${pageData.finding.package_name} ${pageData.finding.package_version}\n${pageData.finding.resource_type}: ${pageData.finding.resource_id}`;
        document.getElementById('link-finding-preview').textContent = preview;
    }
}

function closeLinkTicketModal() {
    document.getElementById('link-ticket-modal').style.display = 'none';
    window.location.reload();
}

function showBulkLinkTicketModal() {
    const count = bulkAffectedFindingIds.length;
    document.getElementById('bulk-link-ticket-modal-title').textContent =
        `Link ${count} Finding${count > 1 ? 's' : ''} to Existing Ticket`;
    document.getElementById('bulk-link-ticket-modal').style.display = 'flex';
    document.getElementById('bulk-existing-ticket-id').value = '';
    document.getElementById('bulk-ticket-validation-status').style.display = 'none';
    document.getElementById('bulk-existing-ticket-preview-section').style.display = 'none';
    document.getElementById('bulk-link-ticket-btn').disabled = true;

    // Update findings preview
    document.getElementById('bulk-link-findings-preview').textContent =
        `${count} findings will be added to the existing ticket`;
}

function closeBulkLinkTicketModal() {
    document.getElementById('bulk-link-ticket-modal').style.display = 'none';
    window.location.reload();
}

async function validateExistingTicket() {
    const ticketId = document.getElementById('existing-ticket-id').value.trim();

    if (!ticketId) {
        alert('Please enter a ticket ID');
        return;
    }

    const statusDiv = document.getElementById('ticket-validation-status');
    statusDiv.style.display = 'block';
    statusDiv.innerHTML = '<div style="color: #858585;">⏳ Validating ticket...</div>';

    try {
        const response = await fetch('/validate_existing_ticket', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                ticket_id: ticketId,
                plugin: 'jira'
            })
        });

        const data = await response.json();

        if (data.valid && data.ticket) {
            // Show success
            statusDiv.innerHTML = '<div style="color: #4ec9b0;">✓ Ticket found and validated</div>';

            // Show ticket preview
            const previewSection = document.getElementById('existing-ticket-preview-section');
            previewSection.style.display = 'block';

            document.getElementById('existing-ticket-summary').textContent = data.ticket.summary;
            document.getElementById('existing-ticket-link').href = data.ticket.url;

            const statusBadge = document.getElementById('existing-ticket-status-badge');
            statusBadge.textContent = data.ticket.status;
            statusBadge.className = 'decision-badge';

            if (data.ticket.is_closed) {
                statusBadge.classList.add('decision-irrelevant');
                statusDiv.innerHTML += '<div style="color: #cca700; margin-top: 8px;">⚠️ Warning: This ticket is closed or resolved</div>';
            } else {
                statusBadge.classList.add('decision-mitigated');
            }

            // Enable link button
            document.getElementById('link-ticket-btn').disabled = false;
        } else {
            statusDiv.innerHTML = '<div style="color: #f48771;">✗ Ticket not found</div>';
            document.getElementById('existing-ticket-preview-section').style.display = 'none';
            document.getElementById('link-ticket-btn').disabled = true;
        }
    } catch (error) {
        console.error('Error validating ticket:', error);
        statusDiv.innerHTML = '<div style="color: #f48771;">✗ Error validating ticket</div>';
        document.getElementById('existing-ticket-preview-section').style.display = 'none';
        document.getElementById('link-ticket-btn').disabled = true;
    }
}

async function validateBulkExistingTicket() {
    const ticketId = document.getElementById('bulk-existing-ticket-id').value.trim();

    if (!ticketId) {
        alert('Please enter a ticket ID');
        return;
    }

    const statusDiv = document.getElementById('bulk-ticket-validation-status');
    statusDiv.style.display = 'block';
    statusDiv.innerHTML = '<div style="color: #858585;">⏳ Validating ticket...</div>';

    try {
        const response = await fetch('/validate_existing_ticket', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                ticket_id: ticketId,
                plugin: 'jira'
            })
        });

        const data = await response.json();

        if (data.valid && data.ticket) {
            // Show success
            statusDiv.innerHTML = '<div style="color: #4ec9b0;">✓ Ticket found and validated</div>';

            // Show ticket preview
            const previewSection = document.getElementById('bulk-existing-ticket-preview-section');
            previewSection.style.display = 'block';

            document.getElementById('bulk-existing-ticket-summary').textContent = data.ticket.summary;
            document.getElementById('bulk-existing-ticket-link').href = data.ticket.url;

            const statusBadge = document.getElementById('bulk-existing-ticket-status-badge');
            statusBadge.textContent = data.ticket.status;
            statusBadge.className = 'decision-badge';

            if (data.ticket.is_closed) {
                statusBadge.classList.add('decision-irrelevant');
                statusDiv.innerHTML += '<div style="color: #cca700; margin-top: 8px;">⚠️ Warning: This ticket is closed or resolved</div>';
            } else {
                statusBadge.classList.add('decision-mitigated');
            }

            // Enable link button
            document.getElementById('bulk-link-ticket-btn').disabled = false;
        } else {
            statusDiv.innerHTML = '<div style="color: #f48771;">✗ Ticket not found</div>';
            document.getElementById('bulk-existing-ticket-preview-section').style.display = 'none';
            document.getElementById('bulk-link-ticket-btn').disabled = true;
        }
    } catch (error) {
        console.error('Error validating ticket:', error);
        statusDiv.innerHTML = '<div style="color: #f48771;">✗ Error validating ticket</div>';
        document.getElementById('bulk-existing-ticket-preview-section').style.display = 'none';
        document.getElementById('bulk-link-ticket-btn').disabled = true;
    }
}

async function linkToExistingTicket() {
    const ticketId = document.getElementById('existing-ticket-id').value.trim();
    const linkBtn = document.getElementById('link-ticket-btn');

    if (!ticketId) {
        alert('Please enter a ticket ID');
        return;
    }

    linkBtn.disabled = true;
    linkBtn.textContent = 'Linking...';

    try {
        const response = await fetch('/link_to_existing_ticket', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                finding_id: pageData.finding.id,
                ticket_id: ticketId,
                plugin: 'jira'
            })
        });

        const data = await response.json();

        if (data.success) {
            alert(`✅ Finding linked to ticket ${ticketId}`);
            window.location.reload();
        } else {
            alert(`❌ Error: ${data.error || 'Failed to link finding'}`);
            linkBtn.disabled = false;
            linkBtn.textContent = 'Link Finding';
        }
    } catch (error) {
        console.error('Error linking to ticket:', error);
        alert('❌ Error linking to ticket');
        linkBtn.disabled = false;
        linkBtn.textContent = 'Link Finding';
    }
}

async function bulkLinkToExistingTicket() {
    const ticketId = document.getElementById('bulk-existing-ticket-id').value.trim();
    const linkBtn = document.getElementById('bulk-link-ticket-btn');

    if (!ticketId) {
        alert('Please enter a ticket ID');
        return;
    }

    if (bulkAffectedFindingIds.length === 0) {
        alert('No findings to link');
        return;
    }

    linkBtn.disabled = true;
    linkBtn.textContent = 'Linking...';

    try {
        const response = await fetch('/bulk_link_to_existing_ticket', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                finding_ids: bulkAffectedFindingIds,
                ticket_id: ticketId,
                plugin: 'jira'
            })
        });

        const data = await response.json();

        if (data.success) {
            alert(`✅ ${data.count} findings linked to ticket ${ticketId}`);
            window.location.reload();
        } else {
            alert(`❌ Error: ${data.error || 'Failed to link findings'}`);
            linkBtn.disabled = false;
            linkBtn.textContent = 'Link Findings';
        }
    } catch (error) {
        console.error('Error linking to ticket:', error);
        alert('❌ Error linking to ticket');
        linkBtn.disabled = false;
        linkBtn.textContent = 'Link Findings';
    }
}

function clearLogs() {
    const body = document.getElementById('log-panel-body');
    body.innerHTML = '<div class="log-entry log-level-info"><div class="log-timestamp">Ready</div><div class="log-message">Logs cleared</div></div>';
}
