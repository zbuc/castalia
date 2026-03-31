/**
 * Main App component with routing.
 */

import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { LoginPage } from './pages/LoginPage';
import { TriagePage } from './pages/TriagePage';
import { FindingsPage } from './pages/FindingsPage';
import { StatsPage } from './pages/StatsPage';
import { RuleRecommendationsPage } from './pages/RuleRecommendationsPage';
import { PreTriageStatsPage } from './pages/PreTriageStatsPage';
import { LogPanel } from './components/LogPanel';
import './styles/global.css';

// Create a client
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
      staleTime: 30000, // 30 seconds
    },
  },
});

// Protected route wrapper
const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', minHeight: '100vh' }}>
        <div>Loading...</div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
};

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            {/* Public routes */}
            <Route path="/login" element={<LoginPage />} />

            {/* Protected routes */}
            <Route
              path="/triage"
              element={
                <ProtectedRoute>
                  <TriagePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/findings"
              element={
                <ProtectedRoute>
                  <FindingsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/stats"
              element={
                <ProtectedRoute>
                  <StatsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/rule-recommendations"
              element={
                <ProtectedRoute>
                  <RuleRecommendationsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/pre-triage-stats"
              element={
                <ProtectedRoute>
                  <PreTriageStatsPage />
                </ProtectedRoute>
              }
            />

            {/* Default redirect */}
            <Route path="/" element={<Navigate to="/triage" replace />} />

            {/* 404 */}
            <Route path="*" element={<div style={{ padding: '40px', textAlign: 'center' }}>
              <h1>404 - Page Not Found</h1>
              <a href="/triage" style={{ color: '#4ec9b0' }}>Go to Triage</a>
            </div>} />
          </Routes>
          {/* Global LogPanel - persists across all routes */}
          <LogPanel />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
