/**
 * Login page.
 */

import React from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { Button } from '../components/common';
import styles from './LoginPage.module.css';

export const LoginPage: React.FC = () => {
  const { isAuthenticated, login, isLoading } = useAuth();

  if (isAuthenticated) {
    return <Navigate to="/triage" replace />;
  }

  return (
    <div className={styles.container}>
      <div className={styles.card}>
        <h1 className={styles.title}>📋 Castalia</h1>
        <p className={styles.subtitle}>Vulnerability Triage System</p>

        <div className={styles.content}>
          <p>Welcome to Castalia. Please log in to continue.</p>
          <Button onClick={login} disabled={isLoading} variant="primary">
            {isLoading ? 'Logging in...' : 'Login (Dev Mode)'}
          </Button>
        </div>
      </div>
    </div>
  );
};
