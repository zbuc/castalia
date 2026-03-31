/**
 * Triage page - main workflow for triaging vulnerability findings.
 */

import React, { useState, useEffect, useCallback } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useNextFinding, useFinding, useSubmitDecision, usePreTriageSuggestion, useStats, useTicketStatus, useTicketConfiguration } from '../api/hooks';
import type { Decision } from '../types';
import { Button, Badge, LoadingSpinner } from '../components/common';
import { KeyboardShortcutsHelp } from '../components/KeyboardShortcutsHelp';
import { BulkApplyModal } from '../components/BulkApplyModal';
import { CreateTicketModal } from '../components/CreateTicketModal';
import { LinkTicketModal } from '../components/LinkTicketModal';
import { Tooltip } from '../components/Tooltip';
import { ResourceTags } from '../components/ResourceTags';
import styles from './TriagePage.module.css';

export const TriagePage: React.FC = () => {
  const queryClient = useQueryClient();

  // Track current finding ID in state (source of truth)
  const [currentFindingId, setCurrentFindingId] = useState<string | undefined>(() => {
    const urlParams = new URLSearchParams(window.location.search);
    return urlParams.get('finding_id') || undefined;
  });

  // Always call both hooks (React rules of hooks require this)
  // useFinding will be disabled when currentFindingId is undefined
  const { data: specificFinding, isLoading: loadingSpecific } = useFinding(currentFindingId);
  const { data: nextFinding, isLoading: loadingNext } = useNextFinding();

  // Determine which finding to use based on whether we have a specific ID
  const finding = currentFindingId ? specificFinding : nextFinding;
  const loadingFinding = currentFindingId ? loadingSpecific : loadingNext;

  const { data: suggestion } = usePreTriageSuggestion(finding?.id);
  const { data: stats } = useStats();
  const submitDecisionMutation = useSubmitDecision();

  const [selectedDecision, setSelectedDecision] = useState<Decision | null>(null);
  const [rationale, setRationale] = useState('');
  const [startTime] = useState(Date.now());
  const [showBulkModal, setShowBulkModal] = useState(false);
  const [showCreateTicketModal, setShowCreateTicketModal] = useState(false);
  const [showLinkTicketModal, setShowLinkTicketModal] = useState(false);

  const { data: ticketConfig } = useTicketConfiguration();
  const { data: ticketStatus } = useTicketStatus(finding?.id);

  // Update URL and state when finding changes
  useEffect(() => {
    if (finding?.id && finding.id !== currentFindingId) {
      setCurrentFindingId(finding.id);
      const newUrl = `${window.location.pathname}?finding_id=${encodeURIComponent(finding.id)}`;
      window.history.pushState({}, '', newUrl);
    }
  }, [finding?.id, currentFindingId]);

  // Reset when finding changes
  useEffect(() => {
    setSelectedDecision(null);
    setRationale('');

    // Pre-fill suggestion if available
    if (suggestion) {
      setSelectedDecision(suggestion.suggested_decision);
      setRationale(suggestion.suggested_rationale);
    }
  }, [finding?.id, suggestion]);

  const handleSubmit = () => {
    if (!selectedDecision || !finding) return;

    const timeSpent = Math.floor((Date.now() - startTime) / 1000);

    submitDecisionMutation.mutate(
      {
        finding_id: finding.id,
        decision: selectedDecision,
        rationale: rationale || 'No rationale provided',
        time_spent: timeSpent,
      },
      {
        onSuccess: () => {
          // Clear the specific finding ID to load next finding
          setCurrentFindingId(undefined);
        },
      }
    );
  };

  const handleSkip = () => {
    // Clear the specific finding ID to use nextFinding query
    setCurrentFindingId(undefined);

    // Force refetch with skip=true by invalidating and refetching
    // with a unique query key, then update the main query
    queryClient.fetchQuery({
      queryKey: ['nextFinding', true, Date.now()], // unique key
      queryFn: async () => {
        const apiClient = (await import('../api/client')).default;
        const { data } = await apiClient.get('/triage/next-finding', {
          params: { skip: true },
        });
        // Update the main nextFinding cache with this result
        queryClient.setQueryData(['nextFinding', false], data);
        return data;
      },
    });
  };

  const handleTemplateClick = (template: string) => {
    setRationale(template);
  };

  const rationaleTemplates = [
    'Dev dependency, not in production',
    'Version already patched',
    'Lambda read-only filesystem prevents exploitation',
    'Package not in execution path',
    'Network isolation prevents exploitation',
  ];

  // Keyboard shortcuts handler
  const handleKeyPress = useCallback((event: KeyboardEvent) => {
    // Don't trigger if user is typing in textarea
    if (event.target instanceof HTMLTextAreaElement || event.target instanceof HTMLInputElement) {
      return;
    }

    switch (event.key) {
      case '1':
        setSelectedDecision('relevant');
        break;
      case '2':
        setSelectedDecision('irrelevant');
        break;
      case '3':
        setSelectedDecision('mitigated');
        break;
      case 'Enter':
        // Check if can submit inline
        if (selectedDecision && (selectedDecision === 'relevant' || rationale.trim().length > 0)) {
          handleSubmit();
        }
        break;
      case 'b':
      case 'B':
        if (selectedDecision) {
          setShowBulkModal(true);
        }
        break;
      case 'n':
      case 'N':
        handleSkip();
        break;
      case '?':
        // Help panel toggle is handled by the component itself
        break;
      default:
        break;
    }
  }, [selectedDecision, rationale, handleSubmit, handleSkip]);

  // Set up keyboard event listener
  useEffect(() => {
    window.addEventListener('keydown', handleKeyPress);
    return () => {
      window.removeEventListener('keydown', handleKeyPress);
    };
  }, [handleKeyPress]);

  if (loadingFinding) {
    return <LoadingSpinner message="Loading next finding..." />;
  }

  if (!finding) {
    return (
      <div className={styles.container}>
        <div className={styles.emptyState}>
          <h2>🎉 No More Findings!</h2>
          <p>All findings have been triaged.</p>
        </div>
      </div>
    );
  }

  const canSubmit = selectedDecision && (selectedDecision === 'relevant' || rationale.trim().length > 0);

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div className={styles.headerTop}>
          <h1>📋 Triage Vulnerability Findings</h1>
          <div className={styles.nav}>
            <a href="/findings">View All Findings</a>
            <a href="/stats">Statistics</a>
          </div>
        </div>

        {stats && (
          <>
            <div className={styles.statsBar}>
              <div className={styles.stat}>
                <span className={styles.statValue}>{stats.untriaged_count}</span>
                <span className={styles.statLabel}>Remaining</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>{stats.triaged_count}</span>
                <span className={styles.statLabel}>Completed</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {stats.total_findings > 0
                    ? Math.round((stats.triaged_count / stats.total_findings) * 100)
                    : 0}%
                </span>
                <span className={styles.statLabel}>Progress</span>
              </div>
            </div>
            <div className={styles.progressBar}>
              <div
                className={styles.progressFill}
                style={{
                  width: `${stats.total_findings > 0
                    ? Math.round((stats.triaged_count / stats.total_findings) * 100)
                    : 0}%`
                }}
              />
            </div>
          </>
        )}
      </header>

      {/* Show existing triage decision if this finding has already been triaged */}
      {finding?.decision && (
        <div className={styles.triageStatusBanner}>
          <div className={styles.bannerIcon}>ℹ️</div>
          <div className={styles.bannerContent}>
            <h3>This finding has already been triaged</h3>
            <div className={styles.bannerDetails}>
              <div className={styles.bannerRow}>
                <span className={styles.bannerLabel}>Decision:</span>
                <Badge type="decision" value={finding.decision} />
              </div>
              {finding.rationale && (
                <div className={styles.bannerRow}>
                  <span className={styles.bannerLabel}>Rationale:</span>
                  <span>{finding.rationale}</span>
                </div>
              )}
              {finding.analyst_name && (
                <div className={styles.bannerRow}>
                  <span className={styles.bannerLabel}>Analyst:</span>
                  <span>{finding.analyst_name}</span>
                </div>
              )}
              {finding.decided_at && (
                <div className={styles.bannerRow}>
                  <span className={styles.bannerLabel}>Decided:</span>
                  <span>{new Date(finding.decided_at).toLocaleString()}</span>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <div className={styles.content}>
        {/* Finding Details */}
        <div className={styles.findingCard}>
          <div className={styles.findingHeader}>
            <h2>
              {finding.cve_id || 'No CVE'}
              {finding.cve_id && (
                <a
                  href={`https://nvd.nist.gov/vuln/detail/${finding.cve_id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={styles.cveLink}
                >
                  →
                </a>
              )}
            </h2>
            <Badge type="severity" value={finding.severity} />
          </div>

          <div className={styles.findingDetails}>
            <div className={styles.detailRow}>
              <span className={styles.label}>Package:</span>
              <span>
                {finding.package_name} {finding.package_version}
                {finding.fixed_version && ` → ${finding.fixed_version}`}
              </span>
            </div>
            <div className={styles.detailRow}>
              <span className={styles.label}>Resource:</span>
              <span className={styles.truncate}>
                {finding.resource_type}: {finding.resource_id}
              </span>
            </div>
            {finding.lambda_layers && (() => {
              try {
                const layers = JSON.parse(finding.lambda_layers);
                if (Array.isArray(layers) && layers.length > 0) {
                  const sourceLayer = finding.source_lambda_layer_arn;
                  return (
                    <div className={styles.detailRow}>
                      <span className={styles.label}>Lambda Layers:</span>
                      <span className={styles.layersList}>
                        {layers.map((layerArn: string, idx: number) => {
                          const layerName = layerArn.split('/').pop() || layerArn;
                          const isSourceLayer = layerArn === sourceLayer;
                          return (
                            <span
                              key={idx}
                              className={`${styles.layerItem} ${isSourceLayer ? styles.layerItemSource : ''}`}
                              title={isSourceLayer ? `${layerArn} (contains vulnerability)` : layerArn}
                            >
                              {isSourceLayer && '⚠️ '}
                              {layerName}
                            </span>
                          );
                        })}
                      </span>
                    </div>
                  );
                }
              } catch (e) {
                // Invalid JSON, ignore
              }
              return null;
            })()}
            <div className={styles.detailRow}>
              <span className={styles.label}>Inspector Score:</span>
              <Tooltip content="AWS Inspector's calculated severity score (0-10). Higher scores indicate more critical vulnerabilities.">
                <span className={styles.score}>{finding.inspector_score.toFixed(1)}</span>
              </Tooltip>
            </div>
            {finding.file_path && (
              <div className={styles.detailRow}>
                <span className={styles.label}>File:</span>
                <span>{finding.file_path}</span>
              </div>
            )}
          </div>

          {finding.description && (
            <div className={styles.description}>
              <h3>Description</h3>
              <p>{finding.description}</p>
            </div>
          )}

          {/* Resource Tags */}
          {finding.resource_tags_parsed && (
            <ResourceTags tags={finding.resource_tags_parsed} />
          )}

          {/* Ticket Integration */}
          {ticketConfig?.jira_configured && (
            <div className={styles.ticketSection}>
              {ticketStatus?.has_ticket ? (
                <div className={styles.ticketStatus}>
                  <span className={styles.ticketLabel}>🎫 Linked Ticket:</span>
                  <a
                    href={ticketStatus.ticket_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={styles.ticketLink}
                  >
                    {ticketStatus.ticket_id}
                  </a>
                </div>
              ) : (
                <div className={styles.ticketActions}>
                  <button
                    className={styles.ticketBtn}
                    onClick={() => setShowCreateTicketModal(true)}
                  >
                    📝 Create Jira Ticket
                  </button>
                  <button
                    className={styles.ticketBtn}
                    onClick={() => setShowLinkTicketModal(true)}
                  >
                    🔗 Link to Existing Ticket
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Decision Panel */}
        <div className={styles.decisionPanel}>
          <h3>Make Decision</h3>

          {suggestion && (
            <div className={styles.suggestion}>
              <span>💡 AI Suggestion: {suggestion.suggested_decision}</span>
              <Tooltip content="AI-generated suggestion based on similar past decisions. Higher confidence indicates the model is more certain about this recommendation.">
                <span className={styles.confidence}>
                  ({Math.round(suggestion.confidence * 100)}% confidence)
                </span>
              </Tooltip>
            </div>
          )}

          <div className={styles.decisionButtons}>
            <Tooltip content="This vulnerability needs attention and remediation" position="bottom">
              <button
                className={`${styles.decisionBtn} ${selectedDecision === 'relevant' ? styles.selected : ''}`}
                onClick={() => setSelectedDecision('relevant')}
              >
                <span className={styles.hotkey}>1</span>
                Relevant
              </button>
            </Tooltip>
            <Tooltip content="This vulnerability does not apply to this environment or usage" position="bottom">
              <button
                className={`${styles.decisionBtn} ${selectedDecision === 'irrelevant' ? styles.selected : ''}`}
                onClick={() => setSelectedDecision('irrelevant')}
              >
                <span className={styles.hotkey}>2</span>
                Irrelevant
              </button>
            </Tooltip>
            <Tooltip content="This vulnerability has already been mitigated through other means" position="bottom">
              <button
                className={`${styles.decisionBtn} ${selectedDecision === 'mitigated' ? styles.selected : ''}`}
                onClick={() => setSelectedDecision('mitigated')}
              >
                <span className={styles.hotkey}>3</span>
                Mitigated
              </button>
            </Tooltip>
          </div>

          <div className={styles.rationaleSection}>
            <label htmlFor="rationale">Rationale:</label>
            <textarea
              id="rationale"
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder="Enter your rationale for this decision..."
              rows={5}
            />
            <div className={styles.templates}>
              <span className={styles.templatesLabel}>Quick templates:</span>
              <div className={styles.templateButtons}>
                {rationaleTemplates.map((template) => (
                  <button
                    key={template}
                    type="button"
                    className={styles.templateBtn}
                    onClick={() => handleTemplateClick(template)}
                    title={`Click to use: ${template}`}
                  >
                    {template}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className={styles.actions}>
            <button
              className={styles.skipBtn}
              onClick={handleSkip}
              title="Skip to next finding (N)"
            >
              Skip (N)
            </button>
            <button
              className={styles.bulkBtn}
              onClick={() => setShowBulkModal(true)}
              disabled={!selectedDecision}
              title="Apply decision to similar findings (B)"
            >
              Bulk Apply (B)
            </button>
            <Button onClick={handleSubmit} disabled={!canSubmit || submitDecisionMutation.isPending}>
              {submitDecisionMutation.isPending ? 'Submitting...' : 'Submit Decision (Enter)'}
            </Button>
          </div>
        </div>
      </div>

      <KeyboardShortcutsHelp />

      {showCreateTicketModal && finding && (
        <CreateTicketModal
          findingIds={[finding.id]}
          onClose={() => setShowCreateTicketModal(false)}
          onSuccess={() => {
            queryClient.invalidateQueries({ queryKey: ['ticketStatus', finding.id] });
            setShowCreateTicketModal(false);
          }}
        />
      )}

      {showLinkTicketModal && finding && (
        <LinkTicketModal
          findingIds={[finding.id]}
          onClose={() => setShowLinkTicketModal(false)}
          onSuccess={() => {
            queryClient.invalidateQueries({ queryKey: ['ticketStatus', finding.id] });
            setShowLinkTicketModal(false);
          }}
        />
      )}

      {showBulkModal && finding && (
        <BulkApplyModal
          currentFinding={finding}
          currentDecision={selectedDecision}
          currentRationale={rationale}
          onClose={() => setShowBulkModal(false)}
          onSuccess={() => {
            // Clear the specific finding ID to load next finding
            setCurrentFindingId(undefined);
            // Invalidate queries to refresh data after bulk action
            queryClient.invalidateQueries({ queryKey: ['nextFinding'] });
            queryClient.invalidateQueries({ queryKey: ['stats'] });
            queryClient.invalidateQueries({ queryKey: ['findings'] });
            setShowBulkModal(false);
          }}
        />
      )}
    </div>
  );
};
