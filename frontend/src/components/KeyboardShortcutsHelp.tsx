/**
 * Keyboard shortcuts help panel.
 */

import React, { useState } from 'react';
import styles from './KeyboardShortcutsHelp.module.css';

export const KeyboardShortcutsHelp: React.FC = () => {
  const [isExpanded, setIsExpanded] = useState(false);

  const toggleExpanded = () => {
    setIsExpanded(!isExpanded);
  };

  return (
    <div className={`${styles.container} ${isExpanded ? styles.expanded : ''}`}>
      <button
        className={styles.toggle}
        onClick={toggleExpanded}
        title="Toggle keyboard shortcuts"
        aria-label="Toggle keyboard shortcuts help"
      >
        ⌨️
      </button>

      {isExpanded && (
        <div className={styles.panel}>
          <h4 className={styles.title}>⌨️  Keyboard Shortcuts</h4>
          <div className={styles.shortcuts}>
            <div className={styles.shortcut}>
              <span className={styles.key}>1</span>
              <span className={styles.label}>Relevant</span>
            </div>
            <div className={styles.shortcut}>
              <span className={styles.key}>2</span>
              <span className={styles.label}>Irrelevant</span>
            </div>
            <div className={styles.shortcut}>
              <span className={styles.key}>3</span>
              <span className={styles.label}>Mitigated</span>
            </div>
            <div className={styles.shortcut}>
              <span className={styles.key}>Enter</span>
              <span className={styles.label}>Submit</span>
            </div>
            <div className={styles.shortcut}>
              <span className={styles.key}>B</span>
              <span className={styles.label}>Bulk apply</span>
            </div>
            <div className={styles.shortcut}>
              <span className={styles.key}>N</span>
              <span className={styles.label}>Next (skip)</span>
            </div>
            <div className={styles.shortcut}>
              <span className={styles.key}>?</span>
              <span className={styles.label}>Toggle help</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
