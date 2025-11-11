/**
 * Pre-Triage Statistics page - displays ML classifier performance.
 */

import React from 'react';
import { usePreTriageStats } from '../api/hooks';
import { LoadingSpinner, Badge } from '../components/common';
import styles from './PreTriageStatsPage.module.css';

export const PreTriageStatsPage: React.FC = () => {
  const { data: stats, isLoading } = usePreTriageStats();

  if (isLoading) {
    return <LoadingSpinner message="Loading pre-triage statistics..." />;
  }

  if (!stats) {
    return (
      <div className={styles.container}>
        <div className={styles.emptyState}>
          <h2>No Pre-Triage Data Available</h2>
          <p>The ML classifier hasn't made any suggestions yet.</p>
        </div>
      </div>
    );
  }

  const totalDecisions = Object.values(stats.by_decision).reduce((a, b) => a + b, 0);
  const relevantRate = stats.by_decision['relevant'] || 0;
  const irrelevantRate = stats.by_decision['irrelevant'] || 0;
  const mitigatedRate = stats.by_decision['mitigated'] || 0;

  const highConfidence = stats.confidence_distribution['high'] || 0;
  const mediumConfidence = stats.confidence_distribution['medium'] || 0;
  const lowConfidence = stats.confidence_distribution['low'] || 0;

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div className={styles.headerTop}>
          <h1>🤖 Pre-Triage Classifier Statistics</h1>
          <div className={styles.nav}>
            <a href="/">Back to Triage</a>
            <a href="/rule-recommendations">Rule Recommendations</a>
            <a href="/stats">Overall Statistics</a>
          </div>
        </div>
        <p className={styles.subtitle}>
          Performance metrics for the AI-powered triage suggestion system. The classifier learns from
          your decisions to suggest triage outcomes with confidence scores.
        </p>
      </header>

      {/* Overview Stats */}
      <div className={styles.overviewSection}>
        <h2>📊 Overview</h2>
        <div className={styles.statsGrid}>
          <div className={styles.statCard}>
            <div className={styles.statValue}>{stats.total_auto_triaged}</div>
            <div className={styles.statLabel}>Total Suggestions</div>
          </div>
          <div className={styles.statCard}>
            <div className={styles.statValue}>
              {totalDecisions > 0 ? Math.round((relevantRate / totalDecisions) * 100) : 0}%
            </div>
            <div className={styles.statLabel}>Relevant</div>
          </div>
          <div className={styles.statCard}>
            <div className={styles.statValue}>
              {totalDecisions > 0 ? Math.round((irrelevantRate / totalDecisions) * 100) : 0}%
            </div>
            <div className={styles.statLabel}>Irrelevant</div>
          </div>
          <div className={styles.statCard}>
            <div className={styles.statValue}>
              {totalDecisions > 0 ? Math.round((mitigatedRate / totalDecisions) * 100) : 0}%
            </div>
            <div className={styles.statLabel}>Mitigated</div>
          </div>
        </div>
      </div>

      {/* Decision Distribution */}
      <div className={styles.section}>
        <h2>📈 Decision Distribution</h2>
        <div className={styles.distributionChart}>
          {Object.entries(stats.by_decision).map(([decision, count]) => (
            <div key={decision} className={styles.barContainer}>
              <div className={styles.barLabel}>
                <span className={styles.decisionName}>{decision}</span>
                <span className={styles.count}>{count}</span>
              </div>
              <div className={styles.bar}>
                <div
                  className={`${styles.barFill} ${styles[`bar${decision.charAt(0).toUpperCase() + decision.slice(1)}`]}`}
                  style={{
                    width: totalDecisions > 0 ? `${(count / totalDecisions) * 100}%` : '0%',
                  }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Confidence Distribution */}
      <div className={styles.section}>
        <h2>🎯 Confidence Distribution</h2>
        <p className={styles.sectionDescription}>
          How confident the ML model is in its suggestions (High: ≥90%, Medium: 70-90%, Low: &lt;70%)
        </p>
        <div className={styles.confidenceGrid}>
          <div className={`${styles.confidenceCard} ${styles.highConfidence}`}>
            <div className={styles.confidenceValue}>{highConfidence}</div>
            <div className={styles.confidenceLabel}>High Confidence</div>
            <div className={styles.confidenceRange}>≥90%</div>
          </div>
          <div className={`${styles.confidenceCard} ${styles.mediumConfidence}`}>
            <div className={styles.confidenceValue}>{mediumConfidence}</div>
            <div className={styles.confidenceLabel}>Medium Confidence</div>
            <div className={styles.confidenceRange}>70-90%</div>
          </div>
          <div className={`${styles.confidenceCard} ${styles.lowConfidence}`}>
            <div className={styles.confidenceValue}>{lowConfidence}</div>
            <div className={styles.confidenceLabel}>Low Confidence</div>
            <div className={styles.confidenceRange}>&lt;70%</div>
          </div>
        </div>
      </div>

      {/* Recent Suggestions */}
      <div className={styles.section}>
        <h2>🕐 Recent Suggestions</h2>
        {stats.recent_pre_triaged && stats.recent_pre_triaged.length > 0 ? (
          <div className={styles.recentTable}>
            <table>
              <thead>
                <tr>
                  <th>CVE</th>
                  <th>Package</th>
                  <th>Severity</th>
                  <th>Suggested Decision</th>
                  <th>Confidence</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {stats.recent_pre_triaged.map((item, idx) => (
                  <tr key={idx}>
                    <td>
                      <code>{item.cve_id || 'N/A'}</code>
                    </td>
                    <td>{item.package_name}</td>
                    <td>
                      <Badge type="severity" value={item.severity} />
                    </td>
                    <td>
                      <span className={`${styles.decisionBadge} ${styles[`decision${item.suggested_decision.charAt(0).toUpperCase() + item.suggested_decision.slice(1)}`]}`}>
                        {item.suggested_decision.toUpperCase()}
                      </span>
                    </td>
                    <td>
                      <span className={styles.confidenceValue}>
                        {Math.round(item.confidence * 100)}%
                      </span>
                    </td>
                    <td className={styles.timestamp}>
                      {new Date(item.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className={styles.noData}>No recent suggestions available</p>
        )}
      </div>

      <div className={styles.infoBox}>
        <h3>ℹ️ About Pre-Triage</h3>
        <p>
          The pre-triage classifier uses a machine learning model trained on your past triage decisions
          to suggest outcomes for new findings. The model learns patterns from your workflow and improves
          over time as you make more decisions.
        </p>
        <p>
          <strong>High confidence</strong> suggestions (≥90%) are highly reliable based on strong historical patterns.
          <strong>Medium confidence</strong> (70-90%) indicates probable matches, while
          <strong>low confidence</strong> (&lt;70%) suggests the model is uncertain and manual review is recommended.
        </p>
      </div>
    </div>
  );
};
