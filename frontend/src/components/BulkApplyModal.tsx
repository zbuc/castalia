/**
 * Modal for bulk applying triage decisions to similar findings.
 */

import React, { useState, useEffect } from 'react';
import { useBulkPreview, useBulkAction } from '../api/hooks';
import type { Finding, Decision, PatternType, BulkPreviewResponse } from '../types';
import { Button } from './common';
import styles from './BulkApplyModal.module.css';

interface BulkApplyModalProps {
  currentFinding: Finding;
  currentDecision: Decision | null;
  currentRationale: string;
  onClose: () => void;
  onSuccess: () => void;
}

export const BulkApplyModal: React.FC<BulkApplyModalProps> = ({
  currentFinding,
  currentDecision,
  currentRationale,
  onClose,
  onSuccess,
}) => {
  const [selectedPattern, setSelectedPattern] = useState<PatternType | null>(null);
  const [preview, setPreview] = useState<BulkPreviewResponse | null>(null);

  const bulkPreviewMutation = useBulkPreview();
  const bulkActionMutation = useBulkAction();

  // Pattern options with descriptions
  const patternOptions: Array<{ type: PatternType; label: string; description: string }> = [
    {
      type: 'same_cve_all_resources',
      label: 'Same CVE (All Resources)',
      description: `All findings with CVE ${currentFinding.cve_id || 'N/A'}`,
    },
    {
      type: 'cve_and_resource_type',
      label: 'Same CVE + Resource Type',
      description: `${currentFinding.cve_id || 'N/A'} in ${currentFinding.resource_type}`,
    },
    {
      type: 'same_package_and_version',
      label: 'Same Package + Version',
      description: `${currentFinding.package_name} ${currentFinding.package_version}`,
    },
  ];

  // Add lambda layer options if applicable
  if (currentFinding.source_lambda_layer_arn) {
    const layerName = currentFinding.source_lambda_layer_arn.split('/').pop();

    patternOptions.push({
      type: 'same_lambda_layer',
      label: 'Same Lambda Layer',
      description: `All findings from ${layerName}`,
    });

    patternOptions.push({
      type: 'same_package_version_and_layer',
      label: 'Same Package + Version + Lambda Layer',
      description: `${currentFinding.package_name} ${currentFinding.package_version} in ${layerName}`,
    });
  }

  // Fetch preview when pattern changes
  useEffect(() => {
    if (selectedPattern) {
      const request = {
        pattern_type: selectedPattern,
        cve_id: currentFinding.cve_id,
        package_name: currentFinding.package_name,
        package_version: currentFinding.package_version,
        resource_type: currentFinding.resource_type,
        source_lambda_layer_arn: currentFinding.source_lambda_layer_arn,
      };

      bulkPreviewMutation.mutate(request, {
        onSuccess: (data) => {
          setPreview(data);
        },
      });
    }
  }, [selectedPattern]);

  const handleApply = () => {
    if (!selectedPattern || !currentDecision || !preview) return;

    const request = {
      pattern_type: selectedPattern,
      decision: currentDecision,
      rationale: currentRationale || 'No rationale provided',
      cve_id: currentFinding.cve_id,
      package_name: currentFinding.package_name,
      package_version: currentFinding.package_version,
      resource_type: currentFinding.resource_type,
      source_lambda_layer_arn: currentFinding.source_lambda_layer_arn,
    };

    bulkActionMutation.mutate(request, {
      onSuccess: () => {
        onSuccess();
        // Note: parent component handles closing the modal
      },
    });
  };

  return (
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div className={styles.header}>
          <h2>Bulk Apply Decision</h2>
          <button className={styles.closeBtn} onClick={onClose} aria-label="Close modal">
            ×
          </button>
        </div>

        <div className={styles.content}>
          {/* Current Decision Summary */}
          <div className={styles.summary}>
            <div className={styles.summaryItem}>
              <span className={styles.label}>Decision:</span>
              <span className={`${styles.badge} ${styles[currentDecision || 'none']}`}>
                {currentDecision || 'None selected'}
              </span>
            </div>
            {currentRationale && (
              <div className={styles.summaryItem}>
                <span className={styles.label}>Rationale:</span>
                <span className={styles.value}>{currentRationale}</span>
              </div>
            )}
          </div>

          {/* Pattern Selection */}
          <div className={styles.section}>
            <h3>Select Pattern</h3>
            <p className={styles.help}>
              Choose which similar findings should receive this decision:
            </p>

            <div className={styles.patternOptions}>
              {patternOptions.map((option) => (
                <button
                  key={option.type}
                  className={`${styles.patternBtn} ${
                    selectedPattern === option.type ? styles.selected : ''
                  }`}
                  onClick={() => setSelectedPattern(option.type)}
                  disabled={bulkPreviewMutation.isPending}
                >
                  <div className={styles.patternLabel}>{option.label}</div>
                  <div className={styles.patternDesc}>{option.description}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Preview */}
          {bulkPreviewMutation.isPending && (
            <div className={styles.loading}>Loading preview...</div>
          )}

          {preview && (
            <div className={styles.section}>
              <h3>Preview</h3>
              <div className={styles.previewStats}>
                <div className={styles.stat}>
                  <span className={styles.statValue}>{preview.total}</span>
                  <span className={styles.statLabel}>Total Findings</span>
                </div>
              </div>

              {preview.breakdown.length > 0 && (
                <div className={styles.breakdown}>
                  <h4>Breakdown by Resource Type:</h4>
                  <ul>
                    {preview.breakdown.map((item) => (
                      <li key={item.resource_type}>
                        <span className={styles.resourceType}>{item.resource_type}:</span>
                        <span className={styles.count}>{item.count}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {preview.findings.length > 0 && (
                <div className={styles.sampleFindings}>
                  <h4>Sample Findings (first {preview.findings.length}):</h4>
                  <ul>
                    {preview.findings.map((finding) => (
                      <li key={finding.id}>
                        <span className={styles.findingCve}>{finding.cve_id || 'No CVE'}</span>
                        {' - '}
                        <span className={styles.findingResource}>
                          {finding.resource_type}: {finding.resource_id}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {preview.total === 0 && (
                <div className={styles.noResults}>
                  No untriaged findings match this pattern.
                </div>
              )}
            </div>
          )}
        </div>

        <div className={styles.footer}>
          <button className={styles.cancelBtn} onClick={onClose}>
            Cancel
          </button>
          <Button
            onClick={handleApply}
            disabled={
              !selectedPattern ||
              !currentDecision ||
              !preview ||
              preview.total === 0 ||
              bulkActionMutation.isPending
            }
          >
            {bulkActionMutation.isPending
              ? 'Applying...'
              : `Apply to ${preview?.total || 0} Findings`}
          </Button>
        </div>
      </div>
    </div>
  );
};
