/**
 * Rule Recommendations page - displays ML-generated automation rules.
 */

import React, { useState } from 'react';
import { useRuleRecommendations, useApproveRule } from '../api/hooks';
import { LoadingSpinner } from '../components/common';
import type { RuleRecommendation } from '../types';
import styles from './RuleRecommendationsPage.module.css';

export const RuleRecommendationsPage: React.FC = () => {
  const { data: recommendations, isLoading } = useRuleRecommendations();
  const approveRuleMutation = useApproveRule();
  const [expandedRules, setExpandedRules] = useState<Set<number>>(new Set());

  const handleApprove = (recommendation: RuleRecommendation, index: number) => {
    if (confirm(`Approve rule: "${recommendation.pattern}"?\n\nThis will auto-classify future findings matching this pattern.`)) {
      approveRuleMutation.mutate(
        { recommendation },
        {
          onSuccess: () => {
            alert('Rule approved! It will be active on next sync.');
          },
          onError: (error) => {
            alert(`Error approving rule: ${error.message}`);
          },
        }
      );
    }
  };

  const handleReject = (index: number) => {
    // Just visually hide it for now
    const card = document.querySelectorAll(`.${styles.recommendationCard}`)[index] as HTMLElement;
    if (card) {
      card.style.display = 'none';
    }
  };

  const toggleExpanded = (index: number) => {
    setExpandedRules((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(index)) {
        newSet.delete(index);
      } else {
        newSet.add(index);
      }
      return newSet;
    });
  };

  const getDecisionClass = (decision: string) => {
    switch (decision) {
      case 'relevant':
        return styles.decisionRelevant;
      case 'irrelevant':
        return styles.decisionIrrelevant;
      case 'mitigated':
        return styles.decisionMitigated;
      default:
        return '';
    }
  };

  const getConfidenceTier = (confidence: number) => {
    if (confidence >= 0.9) return 'high';
    return 'medium';
  };

  if (isLoading) {
    return <LoadingSpinner message="Loading rule recommendations..." />;
  }

  const totalSamples = recommendations?.reduce((sum, rec) => sum + rec.sample_size, 0) || 0;
  const highConfCount = recommendations?.filter((rec) => rec.confidence >= 0.9).length || 0;

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <h1>🤖 Automated Rule Recommendations</h1>
        <p className={styles.subtitle}>
          Based on your triage history, these patterns have been detected and can be automated.
          Review and approve rules to reduce future manual work.
        </p>
      </div>

      {recommendations && recommendations.length > 0 ? (
        <>
          <div className={styles.statsSummary}>
            <div className={styles.statBox}>
              <div className={styles.statValue}>{recommendations.length}</div>
              <div className={styles.statLabel}>Rules Recommended</div>
            </div>
            <div className={styles.statBox}>
              <div className={styles.statValue}>{highConfCount}</div>
              <div className={styles.statLabel}>High Confidence (&gt;90%)</div>
            </div>
            <div className={styles.statBox}>
              <div className={styles.statValue}>{totalSamples}</div>
              <div className={styles.statLabel}>Total Triage Samples</div>
            </div>
          </div>

          {recommendations.map((rec, index) => {
            const confidenceTier = getConfidenceTier(rec.confidence);
            const isExpanded = expandedRules.has(index);

            return (
              <div
                key={index}
                className={`${styles.recommendationCard} ${
                  confidenceTier === 'high' ? styles.highConfidence : styles.mediumConfidence
                }`}
              >
                <div className={styles.recommendationHeader}>
                  <span className={styles.patternTitle}>{rec.pattern}</span>
                  <span
                    className={`${styles.confidenceBadge} ${
                      confidenceTier === 'high' ? styles.confidenceHigh : styles.confidenceMedium
                    }`}
                  >
                    {Math.round(rec.confidence * 100)}% confident
                  </span>
                </div>

                <div className={styles.recommendationDetails}>
                  <div className={styles.detailRow}>
                    <span className={styles.detailLabel}>Rule Type:</span>
                    <span className={styles.detailValue}>
                      {rec.type.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase())}
                    </span>
                  </div>

                  <div className={styles.detailRow}>
                    <span className={styles.detailLabel}>Decision:</span>
                    <span className={styles.detailValue}>
                      <span className={`${styles.decisionBadge} ${getDecisionClass(rec.decision)}`}>
                        {rec.decision.toUpperCase()}
                      </span>
                    </span>
                  </div>

                  <div className={styles.detailRow}>
                    <span className={styles.detailLabel}>Based on:</span>
                    <span className={styles.detailValue}>
                      {rec.sample_size} consistent triage decisions
                    </span>
                  </div>

                  <div className={styles.detailRow}>
                    <span className={styles.detailLabel}>Common Rationale:</span>
                    <span className={styles.detailValue}>{rec.rationale}</span>
                  </div>
                </div>

                <details open={isExpanded}>
                  <summary
                    className={styles.codeToggle}
                    onClick={(e) => {
                      e.preventDefault();
                      toggleExpanded(index);
                    }}
                  >
                    {isExpanded ? '▾' : '▸'} View generated rule code
                  </summary>
                  {isExpanded && (
                    <div className={styles.ruleCode}>
                      <pre>{rec.rule_code}</pre>
                    </div>
                  )}
                </details>

                <div className={styles.actionButtons}>
                  <button
                    className={styles.approveBtn}
                    onClick={() => handleApprove(rec, index)}
                    disabled={approveRuleMutation.isPending}
                  >
                    ✓ Approve & Add to Rules
                  </button>
                  <button
                    className={styles.rejectBtn}
                    onClick={() => handleReject(index)}
                  >
                    ✗ Not Now
                  </button>
                </div>
              </div>
            );
          })}
        </>
      ) : (
        <div className={styles.noRecommendations}>
          <h2>No Rule Recommendations Yet</h2>
          <p>Continue triaging findings to build pattern data.</p>
          <p className={styles.hint}>
            Rules are recommended after 5+ consistent decisions on the same pattern.
          </p>
        </div>
      )}

      <a href="/" className={styles.navLink}>
        ← Back to Triage
      </a>
    </div>
  );
};
