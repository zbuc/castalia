/**
 * Findings list page with filtering and grouping.
 */

import React, { useState } from 'react';
import { useFindings, useFilterOptions, useArchivedFindings } from '../api/hooks';
import { Badge, LoadingSpinner } from '../components/common';
import type { FindingsListResponse, GroupedFindingsResponse } from '../types';
import styles from './FindingsPage.module.css';

export const FindingsPage: React.FC = () => {
  const [section, setSection] = useState<'untriaged' | 'triaged' | 'archived'>('untriaged');
  const [page, setPage] = useState(1);
  const [grouped, setGrouped] = useState(false);
  const [showFilters, setShowFilters] = useState(false);

  // Filter states
  const [severity, setSeverity] = useState<string>('');
  const [resourceType, setResourceType] = useState<string>('');
  const [packageName, setPackageName] = useState<string>('');

  const { data: filterOptions } = useFilterOptions();
  const { data, isLoading } = useFindings(
    section === 'archived' ? 'untriaged' : section,
    {
      page,
      grouped,
      severity: severity || undefined,
      resource_type: resourceType || undefined,
      package_name: packageName || undefined,
    }
  );
  const { data: archivedData, isLoading: archivedLoading } = useArchivedFindings(page);

  const renderGroupedFindings = (response: GroupedFindingsResponse) => {
    const { groups } = response;

    // Sort groups by count, descending (most findings first)
    const sortedGroups = [...groups].sort((a, b) => b.count - a.count);

    return (
      <>
        <div className={styles.resultsHeader}>
          <span>Showing {sortedGroups.length} groups</span>
        </div>

        <div className={styles.groupedView}>
          {sortedGroups.map((group, index) => (
            <details key={index} className={styles.groupCard}>
              <summary className={styles.groupHeader}>
                <div>
                  <strong>{group.title}</strong>
                  <span className={styles.groupCount}>{group.count} findings</span>
                </div>
                <span className={styles.groupPattern}>{group.pattern_type}</span>
              </summary>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>CVE ID</th>
                    <th>Severity</th>
                    <th>Package</th>
                    <th>Resource</th>
                    <th>Score</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {group.findings.slice(0, 5).map((finding) => (
                    <tr key={finding.id}>
                      <td>
                        {finding.cve_id ? (
                          <a
                            href={`https://nvd.nist.gov/vuln/detail/${finding.cve_id}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className={styles.link}
                          >
                            {finding.cve_id}
                          </a>
                        ) : (
                          <span style={{ color: '#858585' }}>No CVE</span>
                        )}
                      </td>
                      <td>
                        <Badge type="severity" value={finding.severity} />
                      </td>
                      <td>
                        {finding.package_name} {finding.package_version}
                      </td>
                      <td className={styles.truncate}>{finding.resource_type}</td>
                      <td className={styles.score}>{finding.inspector_score.toFixed(1)}</td>
                      <td>
                        <a href={`/triage?finding_id=${finding.id}`} className={styles.actionLink}>
                          Start Triage →
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {group.count > 5 && (
                <div className={styles.groupFooter}>
                  ... and {group.count - 5} more findings
                </div>
              )}
            </details>
          ))}
        </div>
      </>
    );
  };

  const clearFilters = () => {
    setSeverity('');
    setResourceType('');
    setPackageName('');
    setPage(1);
  };

  const activeFilterCount = [severity, resourceType, packageName].filter(Boolean).length;

  const renderFindingsList = (response: FindingsListResponse) => {
    const { findings, total_count, page: currentPage, total_pages } = response;

    return (
      <>
        <div className={styles.resultsHeader}>
          <span>Showing {findings.length} of {total_count} findings</span>
          {total_pages > 1 && (
            <div className={styles.pagination}>
              <button
                onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={currentPage === 1}
              >
                ← Previous
              </button>
              <span>Page {currentPage} of {total_pages}</span>
              <button
                onClick={() => setPage(p => Math.min(total_pages, p + 1))}
                disabled={currentPage === total_pages}
              >
                Next →
              </button>
            </div>
          )}
        </div>

        <table className={styles.table}>
          <thead>
            <tr>
              <th>CVE ID</th>
              <th>Severity</th>
              <th>Package</th>
              <th>Resource</th>
              {section === 'untriaged' && <th>Score</th>}
              {section === 'triaged' && (
                <>
                  <th>Decision</th>
                  <th>Triaged By</th>
                </>
              )}
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {findings.map((finding) => (
              <tr key={finding.id}>
                <td>
                  {finding.cve_id ? (
                    <a
                      href={`https://nvd.nist.gov/vuln/detail/${finding.cve_id}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={styles.link}
                    >
                      {finding.cve_id}
                    </a>
                  ) : (
                    <span style={{ color: '#858585' }}>No CVE</span>
                  )}
                </td>
                <td>
                  <Badge type="severity" value={finding.severity} />
                </td>
                <td>
                  {finding.package_name} {finding.package_version}
                </td>
                <td className={styles.truncate}>{finding.resource_type}</td>
                {section === 'untriaged' && (
                  <td className={styles.score}>{finding.inspector_score.toFixed(1)}</td>
                )}
                {section === 'triaged' && (
                  <>
                    <td>
                      <Badge type="decision" value={finding.decision || ''} />
                    </td>
                    <td>{finding.analyst_name || 'Unknown'}</td>
                  </>
                )}
                <td>
                  <a href={`/triage?finding_id=${finding.id}`} className={styles.actionLink}>
                    {section === 'untriaged' ? 'Start Triage →' : 'View →'}
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </>
    );
  };

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <h1>📋 All Findings</h1>
        <nav className={styles.nav}>
          <a href="/triage">← Back to Triage</a>
          <a href="/stats">Statistics</a>
        </nav>
      </header>

      <div className={styles.tabs}>
        <div className={styles.tabButtons}>
          <button
            className={section === 'untriaged' ? styles.activeTab : ''}
            onClick={() => { setSection('untriaged'); setPage(1); }}
          >
            Untriaged
          </button>
          <button
            className={section === 'triaged' ? styles.activeTab : ''}
            onClick={() => { setSection('triaged'); setPage(1); }}
          >
            Triaged
          </button>
          <button
            className={section === 'archived' ? styles.activeTab : ''}
            onClick={() => { setSection('archived'); setPage(1); }}
          >
            Archived
          </button>
        </div>
        <div className={styles.tabRight}>
          {section === 'untriaged' && (
            <label className={styles.groupedToggle}>
              <input
                type="checkbox"
                checked={grouped}
                onChange={(e) => { setGrouped(e.target.checked); setPage(1); }}
              />
              Group Similar
            </label>
          )}
          <button
            className={styles.filterToggle}
            onClick={() => setShowFilters(!showFilters)}
          >
            🔍 Filters
            {activeFilterCount > 0 && (
              <span className={styles.filterBadge}>{activeFilterCount}</span>
            )}
          </button>
        </div>
      </div>

      {showFilters && (
        <div className={styles.filterPanel}>
          <div className={styles.filterGrid}>
            <div className={styles.filterGroup}>
              <label htmlFor="severity-filter">Severity:</label>
              <select
                id="severity-filter"
                value={severity}
                onChange={(e) => { setSeverity(e.target.value); setPage(1); }}
                className={styles.filterSelect}
              >
                <option value="">All Severities</option>
                {filterOptions?.severities.map((sev) => (
                  <option key={sev} value={sev}>
                    {sev}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.filterGroup}>
              <label htmlFor="resource-type-filter">Resource Type:</label>
              <select
                id="resource-type-filter"
                value={resourceType}
                onChange={(e) => { setResourceType(e.target.value); setPage(1); }}
                className={styles.filterSelect}
              >
                <option value="">All Resource Types</option>
                {filterOptions?.resource_types.map((rt) => (
                  <option key={rt} value={rt}>
                    {rt}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.filterGroup}>
              <label htmlFor="package-name-filter">Package Name:</label>
              <input
                id="package-name-filter"
                type="text"
                value={packageName}
                onChange={(e) => { setPackageName(e.target.value); setPage(1); }}
                placeholder="Search packages..."
                className={styles.filterInput}
              />
            </div>

            <div className={styles.filterGroup}>
              <button
                className={styles.clearFiltersBtn}
                onClick={clearFilters}
                disabled={activeFilterCount === 0}
              >
                Clear Filters
              </button>
            </div>
          </div>
        </div>
      )}

      <div className={styles.content}>
        {section === 'archived' ? (
          archivedLoading ? (
            <LoadingSpinner message="Loading archived findings..." />
          ) : archivedData ? (
            renderFindingsList(archivedData)
          ) : (
            <div className={styles.emptyState}>
              <p>No archived findings found.</p>
            </div>
          )
        ) : (
          isLoading ? (
            <LoadingSpinner message="Loading findings..." />
          ) : data ? (
            'findings' in data ? (
              renderFindingsList(data)
            ) : 'groups' in data ? (
              renderGroupedFindings(data)
            ) : (
              <div className={styles.emptyState}>
                <p>No findings found.</p>
              </div>
            )
          ) : (
            <div className={styles.emptyState}>
              <p>No findings found.</p>
            </div>
          )
        )}
      </div>
    </div>
  );
};
