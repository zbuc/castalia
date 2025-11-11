/**
 * Modal for creating Jira tickets from findings.
 */

import React, { useState } from 'react';
import { useCreateTicket } from '../api/hooks';
import { Button } from './common';
import styles from './CreateTicketModal.module.css';

interface CreateTicketModalProps {
  findingIds: string[];
  onClose: () => void;
  onSuccess: () => void;
}

export const CreateTicketModal: React.FC<CreateTicketModalProps> = ({
  findingIds,
  onClose,
  onSuccess,
}) => {
  const [mode, setMode] = useState<'individual' | 'single_bulk'>('individual');
  const [remediationSteps, setRemediationSteps] = useState('');

  const createTicketMutation = useCreateTicket();

  const handleSubmit = () => {
    if (findingIds.length === 0) return;

    createTicketMutation.mutate(
      {
        finding_ids: findingIds,
        mode,
        remediation_steps: remediationSteps,
      },
      {
        onSuccess: () => {
          onSuccess();
          onClose();
        },
      }
    );
  };

  return (
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div className={styles.header}>
          <h2>Create Jira Ticket(s)</h2>
          <button className={styles.closeBtn} onClick={onClose} aria-label="Close modal">
            ×
          </button>
        </div>

        <div className={styles.content}>
          {/* Summary */}
          <div className={styles.summary}>
            <span className={styles.label}>Selected Findings:</span>
            <span className={styles.value}>{findingIds.length}</span>
          </div>

          {/* Mode Selection */}
          {findingIds.length > 1 && (
            <div className={styles.section}>
              <h3>Ticket Creation Mode</h3>
              <div className={styles.modeOptions}>
                <label className={styles.radioOption}>
                  <input
                    type="radio"
                    name="mode"
                    value="individual"
                    checked={mode === 'individual'}
                    onChange={() => setMode('individual')}
                  />
                  <div>
                    <div className={styles.radioLabel}>Individual Tickets</div>
                    <div className={styles.radioDesc}>
                      Create {findingIds.length} separate tickets, one per finding
                    </div>
                  </div>
                </label>

                <label className={styles.radioOption}>
                  <input
                    type="radio"
                    name="mode"
                    value="single_bulk"
                    checked={mode === 'single_bulk'}
                    onChange={() => setMode('single_bulk')}
                  />
                  <div>
                    <div className={styles.radioLabel}>Single Bulk Ticket</div>
                    <div className={styles.radioDesc}>
                      Create 1 ticket containing all {findingIds.length} findings
                    </div>
                  </div>
                </label>
              </div>
            </div>
          )}

          {/* Remediation Steps */}
          <div className={styles.section}>
            <h3>Remediation Steps (Optional)</h3>
            <textarea
              className={styles.textarea}
              value={remediationSteps}
              onChange={(e) => setRemediationSteps(e.target.value)}
              placeholder="Enter remediation steps to include in the ticket..."
              rows={6}
            />
          </div>

          {/* Error Display */}
          {createTicketMutation.isError && (
            <div className={styles.error}>
              Error creating ticket(s): {createTicketMutation.error?.message}
            </div>
          )}
        </div>

        <div className={styles.footer}>
          <button className={styles.cancelBtn} onClick={onClose}>
            Cancel
          </button>
          <Button
            onClick={handleSubmit}
            disabled={createTicketMutation.isPending}
          >
            {createTicketMutation.isPending
              ? 'Creating...'
              : mode === 'individual'
              ? `Create ${findingIds.length} Ticket${findingIds.length > 1 ? 's' : ''}`
              : 'Create Ticket'}
          </Button>
        </div>
      </div>
    </div>
  );
};
