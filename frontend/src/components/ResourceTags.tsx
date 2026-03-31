/**
 * Resource Tags Display Component
 * Shows AWS resource tags in a clean, organized format
 * Completely generic - works with any tag structure
 */

import React, { useState } from 'react';
import styles from './ResourceTags.module.css';

interface ResourceTagsProps {
  tags: Record<string, string>;
  maxVisible?: number;
  priorityTags?: string[];
  hiddenTags?: string[];
}

// Get configuration from environment or use defaults
const getPriorityTags = (): string[] => {
  // Check if environment variable is set
  const envPriority = import.meta.env.VITE_PRIORITY_TAGS;
  if (envPriority) {
    return envPriority.split(',').map((tag: string) => tag.trim());
  }
  // Default: just 'Name' tag as it's common in AWS
  return ['Name'];
};

const getHiddenTags = (): string[] => {
  // Check if environment variable is set
  const envHidden = import.meta.env.VITE_HIDDEN_TAGS;
  if (envHidden) {
    return envHidden.split(',').map((tag: string) => tag.trim());
  }
  // Default: hide common AWS internal tags
  return [
    'aws:cloudformation:stack-name',
    'aws:cloudformation:stack-id',
    'aws:cloudformation:logical-id',
  ];
};

export const ResourceTags: React.FC<ResourceTagsProps> = ({
  tags,
  maxVisible = 5,
  priorityTags = getPriorityTags(),
  hiddenTags = getHiddenTags(),
}) => {
  const [showAll, setShowAll] = useState(false);

  if (!tags || Object.keys(tags).length === 0) {
    return null;
  }

  // Filter out hidden tags
  const tagEntries = Object.entries(tags).filter(([key]) => !hiddenTags.includes(key));

  // Sort: priority tags first, then alphabetically
  const sortedTags = tagEntries.sort((a, b) => {
    const aPriority = priorityTags.indexOf(a[0]);
    const bPriority = priorityTags.indexOf(b[0]);

    if (aPriority !== -1 && bPriority !== -1) {
      return aPriority - bPriority;
    }
    if (aPriority !== -1) return -1;
    if (bPriority !== -1) return 1;

    return a[0].localeCompare(b[0]);
  });

  const visibleTags = showAll ? sortedTags : sortedTags.slice(0, maxVisible);
  const hiddenCount = sortedTags.length - maxVisible;

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <h4 className={styles.title}>🏷️ Resource Tags</h4>
        {hiddenCount > 0 && !showAll && (
          <button className={styles.showMoreBtn} onClick={() => setShowAll(true)}>
            +{hiddenCount} more
          </button>
        )}
        {showAll && sortedTags.length > maxVisible && (
          <button className={styles.showMoreBtn} onClick={() => setShowAll(false)}>
            Show less
          </button>
        )}
      </div>

      <div className={styles.tags}>
        {visibleTags.map(([key, value]) => (
          <div
            key={key}
            className={`${styles.tag} ${priorityTags.includes(key) ? styles.priority : ''}`}
          >
            <span className={styles.tagKey}>{key}</span>
            <span className={styles.tagValue}>{value}</span>
          </div>
        ))}
      </div>
    </div>
  );
};
