/**
 * Badge component for severity and decision indicators.
 */

import React from 'react';
import styles from './Badge.module.css';

interface BadgeProps {
  type: 'severity' | 'decision';
  value: string;
}

export const Badge: React.FC<BadgeProps> = ({ type, value }) => {
  const className = `${styles.badge} ${styles[type]} ${styles[value.toLowerCase().replace(' ', '-')]}`;

  return <span className={className}>{value}</span>;
};
