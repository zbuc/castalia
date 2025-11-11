/**
 * Statistics page.
 */

import React from 'react';
import { useStats, useExportTrainingData } from '../api/hooks';
import { LoadingSpinner, Badge } from '../components/common';
import styles from './StatsPage.module.css';

export const StatsPage: React.FC = () => {
  const { data: stats, isLoading } = useStats();
  const exportTrainingDataMutation = useExportTrainingData();

  const handleExportTrainingData = () => {
    if (confirm('Export all triaged findings as training data for ML models?\n\nThis will download a JSON file with all triage decisions.')) {
      exportTrainingDataMutation.mutate(undefined, {
        onSuccess: (data: any) => {
          // Create blob and download
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = `training-data-${new Date().toISOString().split('T')[0]}.json`;
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          URL.revokeObjectURL(url);
          alert('Training data exported successfully!');
        },
        onError: (error) => {
          alert(`Error exporting training data: ${error.message}`);
        },
      });
    }
  };

  if (isLoading) {
    return <LoadingSpinner message="Loading statistics..." />;
  }

  if (!stats) {
    return <div>No statistics available.</div>;
  }

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div className={styles.headerTop}>
          <h1>📊 Statistics</h1>
          <div className={styles.headerActions}>
            <button
              className={styles.exportBtn}
              onClick={handleExportTrainingData}
              disabled={exportTrainingDataMutation.isPending || stats.triaged_count === 0}
              title="Export training data for ML models"
            >
              {exportTrainingDataMutation.isPending ? '📥 Exporting...' : '📥 Export Training Data'}
            </button>
            <nav className={styles.nav}>
              <a href="/triage">Triage</a>
              <a href="/findings">View Findings</a>
              <a href="/rule-recommendations">Rule Recommendations</a>
              <a href="/pre-triage-stats">Pre-Triage Stats</a>
            </nav>
          </div>
        </div>
      </header>

      <div className={styles.content}>
        {/* Overview Cards */}
        <div className={styles.cards}>
          <div className={styles.card}>
            <div className={styles.cardValue}>{stats.total_findings}</div>
            <div className={styles.cardLabel}>Total Findings</div>
          </div>
          <div className={styles.card}>
            <div className={styles.cardValue}>{stats.triaged_count}</div>
            <div className={styles.cardLabel}>Triaged</div>
          </div>
          <div className={styles.card}>
            <div className={styles.cardValue}>{stats.untriaged_count}</div>
            <div className={styles.cardLabel}>Untriaged</div>
          </div>
          <div className={styles.card}>
            <div className={styles.cardValue}>{stats.archived_count}</div>
            <div className={styles.cardLabel}>Archived</div>
          </div>
          <div className={styles.card}>
            <div className={styles.cardValue}>
              {stats.triaged_count > 0
                ? Math.round((stats.triaged_count / stats.total_findings) * 100)
                : 0}%
            </div>
            <div className={styles.cardLabel}>Progress</div>
          </div>
        </div>

        {/* By Decision */}
        <div className={styles.section}>
          <h2>By Decision</h2>
          <div className={styles.breakdown}>
            {Object.entries(stats.by_decision).map(([decision, count]) => (
              <div key={decision} className={styles.breakdownItem}>
                <Badge type="decision" value={decision} />
                <span className={styles.count}>{count}</span>
              </div>
            ))}
          </div>
        </div>

        {/* By Severity */}
        <div className={styles.section}>
          <h2>By Severity</h2>
          <div className={styles.breakdown}>
            {Object.entries(stats.by_severity).map(([severity, count]) => (
              <div key={severity} className={styles.breakdownItem}>
                <Badge type="severity" value={severity} />
                <span className={styles.count}>{count}</span>
              </div>
            ))}
          </div>
        </div>

        {/* By Resource Type */}
        <div className={styles.section}>
          <h2>By Resource Type</h2>
          <div className={styles.list}>
            {Object.entries(stats.by_resource_type)
              .sort((a, b) => b[1] - a[1])
              .map(([type, count]) => (
                <div key={type} className={styles.listItem}>
                  <span>{type}</span>
                  <span className={styles.count}>{count}</span>
                </div>
              ))}
          </div>
        </div>

        {/* Recent Decisions */}
        <div className={styles.section}>
          <h2>Recent Decisions</h2>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>CVE</th>
                <th>Package</th>
                <th>Severity</th>
                <th>Decision</th>
                <th>Analyst</th>
              </tr>
            </thead>
            <tbody>
              {stats.recent_decisions.map((decision) => (
                <tr key={decision.finding_id}>
                  <td>{decision.cve_id || 'No CVE'}</td>
                  <td>{decision.package_name}</td>
                  <td>
                    <Badge type="severity" value={decision.severity} />
                  </td>
                  <td>
                    <Badge type="decision" value={decision.decision} />
                  </td>
                  <td>{decision.analyst_name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
