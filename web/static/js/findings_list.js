// Findings List JavaScript
// Handles grouping and bulk triage for the findings list page

// Global state
let selectedGroupData = null;
let selectedDecision = null;

// ===== Grouping Toggle =====

function toggleGrouping() {
    const currentUrl = new URL(window.location.href);
    const isGrouped = currentUrl.searchParams.get('grouped') === 'true';

    if (isGrouped) {
        currentUrl.searchParams.delete('grouped');
    } else {
        currentUrl.searchParams.set('grouped', 'true');
    }

    // Reset to first page when toggling
    currentUrl.searchParams.delete('page');

    window.location.href = currentUrl.toString();
}

// ===== Group Expand/Collapse =====

function toggleGroup(groupIndex) {
    const groupHeader = document.querySelector(`[data-group-index="${groupIndex}"]`);
    const groupFindings = document.getElementById(`group-findings-${groupIndex}`);
    const toggleIcon = groupHeader.querySelector('.group-toggle-icon');

    if (groupFindings.style.display === 'none') {
        groupFindings.style.display = 'table-row-group';
        toggleIcon.textContent = '▼';
        groupHeader.classList.add('expanded');
    } else {
        groupFindings.style.display = 'none';
        toggleIcon.textContent = '▶';
        groupHeader.classList.remove('expanded');
    }
}

function expandAllGroups() {
    document.querySelectorAll('.group-findings').forEach((groupFindings, index) => {
        groupFindings.style.display = 'table-row-group';
        const groupHeader = document.querySelector(`[data-group-index="${index}"]`);
        const toggleIcon = groupHeader.querySelector('.group-toggle-icon');
        toggleIcon.textContent = '▼';
        groupHeader.classList.add('expanded');
    });
}

function collapseAllGroups() {
    document.querySelectorAll('.group-findings').forEach((groupFindings, index) => {
        groupFindings.style.display = 'none';
        const groupHeader = document.querySelector(`[data-group-index="${index}"]`);
        const toggleIcon = groupHeader.querySelector('.group-toggle-icon');
        toggleIcon.textContent = '▶';
        groupHeader.classList.remove('expanded');
    });
}

// ===== Bulk Triage for Groups =====

function showGroupBulkTriageModal(groupIndex, groupData) {
    selectedGroupData = groupData;

    // Store finding IDs in global state
    bulkAffectedFindingIds = groupData.findings.map(f => f.id);

    // Show modal
    const modal = document.getElementById('group-bulk-triage-modal');
    modal.style.display = 'flex';

    // Update modal header
    const count = bulkAffectedFindingIds.length;
    document.getElementById('group-bulk-triage-title').textContent =
        `Bulk Triage ${count} Finding${count > 1 ? 's' : ''}`;

    // Update group summary
    document.getElementById('group-summary-text').textContent = groupData.title;
    document.getElementById('group-count-text').textContent = `${count} findings`;

    const resourceTypes = groupData.resource_types.join(', ');
    document.getElementById('group-resources-text').textContent = resourceTypes;

    const scoreRange = `${groupData.score_range.min} - ${groupData.score_range.max}`;
    document.getElementById('group-scores-text').textContent = scoreRange;

    // Reset decision selection
    selectedDecision = null;
    document.querySelectorAll('.group-decision-btn').forEach(btn => {
        btn.classList.remove('selected');
    });
    document.getElementById('group-rationale-input').value = '';
    document.getElementById('group-bulk-apply-btn').disabled = true;
}

function closeGroupBulkTriageModal() {
    document.getElementById('group-bulk-triage-modal').style.display = 'none';
    selectedGroupData = null;
    selectedDecision = null;
}

function selectGroupDecision(decision) {
    selectedDecision = decision;

    document.querySelectorAll('.group-decision-btn').forEach(btn => {
        btn.classList.remove('selected');
    });
    const selectedBtn = document.querySelector(`[data-group-decision="${decision}"]`);
    if (selectedBtn) {
        selectedBtn.classList.add('selected');
    }

    updateGroupBulkApplyButton();
}

function updateGroupBulkApplyButton() {
    const hasDecision = selectedDecision !== null;
    const rationaleInput = document.getElementById('group-rationale-input');
    const hasRationale = rationaleInput && rationaleInput.value.trim().length > 0;
    const applyBtn = document.getElementById('group-bulk-apply-btn');

    if (applyBtn) {
        applyBtn.disabled = !hasDecision || (selectedDecision !== 'relevant' && !hasRationale);
    }
}

async function applyGroupBulkTriage() {
    if (!selectedDecision || !selectedGroupData) return;

    const rationaleInput = document.getElementById('group-rationale-input');
    const rationale = rationaleInput ? rationaleInput.value.trim() : '';

    if (!rationale && selectedDecision !== 'relevant') {
        alert('Please provide a rationale');
        return;
    }

    const count = bulkAffectedFindingIds.length;
    if (!confirm(`Apply ${selectedDecision.toUpperCase()} to ${count} findings?\n\nThis will triage multiple findings at once.`)) {
        return;
    }

    const applyBtn = document.getElementById('group-bulk-apply-btn');
    applyBtn.disabled = true;
    applyBtn.textContent = 'Applying...';

    try {
        const response = await fetch('/bulk_action', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                pattern_type: selectedGroupData.pattern_type,
                cve_id: selectedGroupData.pattern_data.cve_id,
                package_name: selectedGroupData.pattern_data.package_name,
                package_version: selectedGroupData.pattern_data.package_version,
                resource_type: selectedGroupData.pattern_data.resource_type,
                source_lambda_layer_arn: selectedGroupData.pattern_data.source_lambda_layer_arn,
                decision: selectedDecision,
                rationale: rationale
            })
        });

        const data = await response.json();

        let msg = `✅ Applied to ${data.count} similar findings`;
        if (data.resources && data.resources.length > 0) {
            msg += '\n\nFirst few resources:\n' + data.resources.slice(0, 5).join('\n');
        }
        alert(msg);

        // If decision was "relevant", offer ticket options
        const jiraConfigured = document.body.dataset.jiraConfigured === 'true';
        if (selectedDecision === 'relevant' && bulkAffectedFindingIds.length > 0 && jiraConfigured) {
            closeGroupBulkTriageModal();
            showTicketOptionsPrompt('bulk', jiraConfigured);
            return;
        }

        window.location.reload();
    } catch (err) {
        console.error('Error applying bulk decision:', err);
        alert('Error applying bulk decision');
        applyBtn.disabled = false;
        applyBtn.textContent = 'Apply to All';
    }
}

// ===== Page Initialization =====

document.addEventListener('DOMContentLoaded', () => {
    // Add event listener for rationale input
    const rationaleInput = document.getElementById('group-rationale-input');
    if (rationaleInput) {
        rationaleInput.addEventListener('input', updateGroupBulkApplyButton);
    }

    // Set initial button state based on URL
    const currentUrl = new URL(window.location.href);
    const isGrouped = currentUrl.searchParams.get('grouped') === 'true';
    const toggleBtn = document.getElementById('toggle-grouping-btn');
    if (toggleBtn) {
        toggleBtn.textContent = isGrouped ? 'Show Flat List' : 'Group Similar Findings';
    }
});
