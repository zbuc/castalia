/**
 * Modal for linking findings to existing Jira tickets.
 */

import React, { useState } from 'react';
import { useLinkTicket, useValidateTicket } from '../api/hooks';
import { Button } from './common';
import styles from './LinkTicketModal.module.css';

interface LinkTicketModalProps {
  findingIds: string[];
  onClose: () => void;
  onSuccess: () => void;
}

export const LinkTicketModal: React.FC<LinkTicketModalProps> = ({
  findingIds,
  onClose,
  onSuccess,
}) => {
  const [ticketId, setTicketId] = useState('');
  const [remediationSteps, setRemediationSteps] = useState('');
  const [validationAttempted, setValidationAttempted] = useState(false);

  const validateTicketMutation = useValidateTicket();
  const linkTicketMutation = useLinkTicket();

  const handleValidate = () => {
    if (!ticketId.trim()) return;

    setValidationAttempted(true);
    validateTicketMutation.mutate({
      ticket_id: ticketId.trim(),
    });
  };

  const handleSubmit = () => {
    if (!ticketId.trim() || findingIds.length === 0) return;

    linkTicketMutation.mutate(
      {
        ticket_id: ticketId.trim(),
        finding_ids: findingIds,
        remediation_steps: remediationSteps || undefined,
      },
      {
        onSuccess: () => {
          onSuccess();
          onClose();
        },
      }
    );
  };

  const ticketValid = validateTicketMutation.isSuccess && validateTicketMutation.data?.valid;

  return (
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div className={styles.header}>
          <h2>Link to Existing Jira Ticket</h2>
          <button className={styles.closeBtn} onClick={onClose} aria-label="Close modal">
            ×
          </button>
        </div>

        <div className={styles.content}>
          {/* Summary */}
          <div className={styles.summary}>
            <span className={styles.label}>Findings to Link:</span>
            <span className={styles.value}>{findingIds.length}</span>
          </div>

          {/* Ticket ID Input */}
          <div className={styles.section}>
            <h3>Jira Ticket ID</h3>
            <div className={styles.ticketInputGroup}>
              <input
                type="text"
                className={styles.input}
                value={ticketId}
                onChange={(e) => {
                  setTicketId(e.target.value);
                  setValidationAttempted(false);
                }}
                placeholder="e.g., PROJ-123"
              />
              <button
                className={styles.validateBtn}
                onClick={handleValidate}
                disabled={!ticketId.trim() || validateTicketMutation.isPending}
              >
                {validateTicketMutation.isPending ? 'Validating...' : 'Validate'}
              </button>
            </div>

            {/* Validation Results */}
            {validationAttempted && validateTicketMutation.isSuccess && (
              <div className={ticketValid ? styles.successMsg : styles.errorMsg}>
                {ticketValid ? (
                  <>
                    ✓ Ticket found: {validateTicketMutation.data.ticket?.summary}
                  </>
                ) : (
                  <>
                    ✗ {validateTicketMutation.data.error || 'Ticket not found'}
                  </>
                )}
              </div>
            )}

            {validationAttempted && validateTicketMutation.isError && (
              <div className={styles.errorMsg}>
                Error validating ticket: {validateTicketMutation.error?.message}
              </div>
            )}
          </div>

          {/* Remediation Steps */}
          <div className={styles.section}>
            <h3>Remediation Steps (Optional)</h3>
            <textarea
              className={styles.textarea}
              value={remediationSteps}
              onChange={(e) => setRemediationSteps(e.target.value)}
              placeholder="Enter additional remediation steps to append to the ticket..."
              rows={5}
            />
          </div>

          {/* Link Error Display */}
          {linkTicketMutation.isError && (
            <div className={styles.errorMsg}>
              Error linking to ticket: {linkTicketMutation.error?.message}
            </div>
          )}
        </div>

        <div className={styles.footer}>
          <button className={styles.cancelBtn} onClick={onClose}>
            Cancel
          </button>
          <Button
            onClick={handleSubmit}
            disabled={!ticketId.trim() || linkTicketMutation.isPending}
          >
            {linkTicketMutation.isPending
              ? 'Linking...'
              : `Link ${findingIds.length} Finding${findingIds.length > 1 ? 's' : ''}`}
          </Button>
        </div>
      </div>
    </div>
  );
};
