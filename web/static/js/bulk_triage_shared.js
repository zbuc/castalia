// Shared Bulk Triage Functions
// Used by both triage.js and findings_list.js

// Global state for bulk operations
let bulkAffectedFindingIds = [];

// ===== Bulk Preview =====

function updateBulkPreview(patternType, findingData, previewElementId = 'bulk-preview', countElementId = 'bulk-count', applyBtnId = 'bulk-apply-btn') {
    const bulkPreview = document.getElementById(previewElementId);

    if (bulkPreview) {
        bulkPreview.innerHTML = '<div style="color: #858585;">Loading...</div>';
    }

    fetch('/bulk_preview', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            pattern_type: patternType,
            cve_id: findingData.cve_id,
            package_name: findingData.package_name,
            package_version: findingData.package_version,
            resource_type: findingData.resource_type,
            source_lambda_layer_arn: findingData.source_lambda_layer_arn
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

        const bulkCount = document.getElementById(countElementId);
        if (bulkCount) {
            bulkCount.textContent = data.total;
        }

        setupStickyTooltip('.findings-tooltip-trigger', '.findings-tooltip');

        const bulkApplyBtn = document.getElementById(applyBtnId);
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

// ===== Ticket Options Prompt =====

function showTicketOptionsPrompt(mode, jiraConfigured) {
    const count = mode === 'bulk' ? bulkAffectedFindingIds.length : 1;
    const message = `Ticket Options for ${count} finding${count > 1 ? 's' : ''}:\n\nWhat would you like to do?`;

    const choice = prompt(`${message}\n\nEnter 1 to Create New Ticket\nEnter 2 to Link to Existing Ticket\nEnter 0 to Skip`);

    if (choice === '1') {
        if (mode === 'bulk') {
            showBulkTicketModal();
        } else {
            showTicketModal();
        }
    } else if (choice === '2') {
        if (mode === 'bulk') {
            showBulkLinkTicketModal();
        } else {
            showLinkTicketModal();
        }
    } else {
        window.location.reload();
    }
}

// ===== Bulk Ticket Modal Functions =====

function showBulkTicketModal() {
    const count = bulkAffectedFindingIds.length;
    document.getElementById('bulk-ticket-modal-title').textContent =
        `Create Tickets for ${count} Finding${count > 1 ? 's' : ''}`;
    document.getElementById('bulk-ticket-modal').style.display = 'flex';
    updateBulkTicketPreview();
}

function closeBulkTicketModal() {
    document.getElementById('bulk-ticket-modal').style.display = 'none';
    document.getElementById('bulk-remediation-steps').value = '';

    const preview = document.getElementById('bulk-ticket-preview');
    const btns = document.querySelectorAll('.preview-toggle-btn');
    if (preview && preview.style.display === 'block' && btns.length > 1) {
        preview.style.display = 'none';
        btns[1].innerHTML = '<span id="bulk-preview-toggle-icon">▶</span> Show Ticket Preview';
    }
}

function toggleBulkTicketPreview() {
    const preview = document.getElementById('bulk-ticket-preview');
    const icon = document.getElementById('bulk-preview-toggle-icon');
    const btn = document.querySelectorAll('.preview-toggle-btn')[1];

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

function updateBulkTicketPreview(findingData = null) {
    if (!findingData) {
        // Try to get from pageData global (triage page)
        if (typeof pageData !== 'undefined' && pageData.finding) {
            findingData = pageData.finding;
        } else {
            console.warn('No finding data available for preview');
            return;
        }
    }

    if (bulkAffectedFindingIds.length === 0) return;

    const mode = document.querySelector('input[name="bulk-mode"]:checked')?.value || 'individual';
    const remediationSteps = document.getElementById('bulk-remediation-steps')?.value || '';
    const count = bulkAffectedFindingIds.length;

    const modeText = mode === 'individual'
        ? `Individual tickets (${count} separate tickets)`
        : `Single bulk ticket (1 ticket covering all ${count} findings)`;
    document.getElementById('bulk-preview-mode').textContent = modeText;

    document.getElementById('bulk-preview-count').textContent = `${count} findings`;

    const summary = `${findingData.cve_id || 'Vulnerability'} in ${findingData.package_name} ${findingData.package_version}`;
    document.getElementById('bulk-preview-summary').textContent = summary;

    let commonDetails = `**CVE:** ${findingData.cve_id || 'N/A'}\n`;
    commonDetails += `**Package:** ${findingData.package_name} ${findingData.package_version}\n`;
    commonDetails += `**Fixed Version:** ${findingData.fixed_version || 'N/A'}\n`;
    commonDetails += `**Severity:** ${findingData.severity}\n`;
    commonDetails += `**Resource Type:** ${findingData.resource_type}`;
    document.getElementById('bulk-preview-common').textContent = commonDetails;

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
        description += `**Type:** ${findingData.resource_type}\n`;
        description += `**ID:** [Will vary per ticket]\n\n`;
    }

    if (remediationSteps) {
        description += `## Remediation Steps\n\n${remediationSteps}\n\n`;
    }

    description += `## Additional Information\n\n`;
    description += `Finding IDs: [Will be included in ticket]`;

    document.getElementById('bulk-preview-description').textContent = description;
}

async function generateBulkRemediationSuggestion(findingData = null) {
    const btn = document.getElementById('bulk-suggest-btn');
    const textarea = document.getElementById('bulk-remediation-steps');

    if (!findingData) {
        if (typeof pageData !== 'undefined' && pageData.finding) {
            findingData = pageData.finding;
        } else {
            console.error('No finding data available');
            return;
        }
    }

    btn.disabled = true;
    btn.textContent = '⏳ Generating...';

    try {
        const response = await fetch('/generate_remediation', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                finding_id: findingData.id,
                is_bulk: true,
                pattern_type: document.querySelector('input[name="pattern_type"]:checked')?.value
            })
        });

        const data = await response.json();
        textarea.value = data.remediation;
        updateBulkTicketPreview(findingData);
    } catch (error) {
        console.error('Error generating bulk remediation:', error);
        alert('Failed to generate remediation suggestion');
    } finally {
        btn.disabled = false;
        btn.textContent = '✨ Generate Suggestion';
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
    toggleLogPanel();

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

// ===== Bulk Link to Existing Ticket =====

function showBulkLinkTicketModal() {
    const count = bulkAffectedFindingIds.length;
    document.getElementById('bulk-link-ticket-modal-title').textContent =
        `Link ${count} Finding${count > 1 ? 's' : ''} to Existing Ticket`;
    document.getElementById('bulk-link-ticket-modal').style.display = 'flex';
    document.getElementById('bulk-existing-ticket-id').value = '';
    document.getElementById('bulk-ticket-validation-status').style.display = 'none';
    document.getElementById('bulk-existing-ticket-preview-section').style.display = 'none';
    document.getElementById('bulk-link-ticket-btn').disabled = true;

    document.getElementById('bulk-link-findings-preview').textContent =
        `${count} findings will be added to the existing ticket`;
}

function closeBulkLinkTicketModal() {
    document.getElementById('bulk-link-ticket-modal').style.display = 'none';
    window.location.reload();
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
            statusDiv.innerHTML = '<div style="color: #4ec9b0;">✓ Ticket found and validated</div>';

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

// ===== Log Panel =====

function toggleLogPanel() {
    const panel = document.getElementById('log-panel');
    const isVisible = panel.classList.contains('visible');

    if (isVisible) {
        panel.classList.remove('visible');
    } else {
        panel.classList.add('visible');
        const body = document.getElementById('log-panel-body');
        if (body) {
            body.scrollTop = body.scrollHeight;
        }
    }
}

function clearLogs() {
    const body = document.getElementById('log-panel-body');
    body.innerHTML = '<div class="log-entry log-level-info"><div class="log-timestamp">Ready</div><div class="log-message">Logs cleared</div></div>';
}
