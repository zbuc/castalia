/**
 * Real-time logging panel with Server-Sent Events streaming.
 */

import React, { useState, useEffect, useRef } from 'react';
import styles from './LogPanel.module.css';

interface LogEntry {
  timestamp: string;
  level: 'info' | 'success' | 'warning' | 'error';
  message: string;
}

export const LogPanel: React.FC = () => {
  const [isExpanded, setIsExpanded] = useState(false);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [isConnected, setIsConnected] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const logsEndRef = useRef<HTMLDivElement>(null);
  const eventSourceRef = useRef<EventSource | null>(null);
  const isExpandedRef = useRef(isExpanded);

  // Auto-scroll to bottom when new logs arrive (only if expanded)
  useEffect(() => {
    if (isExpanded && logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs, isExpanded]);

  // Keep ref in sync with state
  useEffect(() => {
    isExpandedRef.current = isExpanded;
  }, [isExpanded]);

  // Reset unread count when panel is expanded
  useEffect(() => {
    if (isExpanded) {
      setUnreadCount(0);
    }
  }, [isExpanded]);

  // Connect to SSE stream on mount (keep connection alive regardless of expanded state)
  useEffect(() => {
    if (!eventSourceRef.current) {
      const eventSource = new EventSource('http://localhost:8000/api/logs/stream');
      eventSourceRef.current = eventSource;

      eventSource.onopen = () => {
        setIsConnected(true);
        console.log('Log stream connected');
      };

      eventSource.onmessage = (event) => {
        try {
          const logEntry: LogEntry = JSON.parse(event.data);
          setLogs((prev) => [...prev.slice(-99), logEntry]); // Keep last 100 logs

          // Increment unread count if panel is minimized
          if (!isExpandedRef.current) {
            setUnreadCount((prevCount) => prevCount + 1);
          }
        } catch (err) {
          console.error('Failed to parse log entry:', err);
        }
      };

      eventSource.onerror = (error) => {
        console.error('SSE error:', error);
        setIsConnected(false);
        eventSource.close();
        eventSourceRef.current = null;
      };
    }

    // Cleanup only on unmount
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
        setIsConnected(false);
      }
    };
  }, []); // Empty dependency array - connect once on mount

  const clearLogs = () => {
    setLogs([]);
  };

  const toggleExpanded = () => {
    setIsExpanded(!isExpanded);
  };

  const formatTimestamp = (timestamp: string) => {
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', {
      hour12: false,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  };

  return (
    <div className={`${styles.container} ${isExpanded ? styles.expanded : ''}`}>
      {isExpanded && (
        <div className={styles.panel}>
          <div className={styles.header}>
            <div className={styles.headerLeft}>
              <h4 className={styles.title}>System Logs</h4>
              <div className={styles.status}>
                <span className={`${styles.indicator} ${isConnected ? styles.connected : styles.disconnected}`} />
                <span className={styles.statusText}>
                  {isConnected ? 'Connected' : 'Disconnected'}
                </span>
              </div>
            </div>
            <div className={styles.headerRight}>
              <button
                className={styles.clearBtn}
                onClick={clearLogs}
                title="Clear logs"
              >
                Clear
              </button>
              <button
                className={styles.closeBtn}
                onClick={toggleExpanded}
                title="Close logs"
              >
                ×
              </button>
            </div>
          </div>

          <div className={styles.logsContainer}>
            {logs.length === 0 ? (
              <div className={styles.emptyState}>
                <span>No logs yet. Logs will appear here as operations execute.</span>
              </div>
            ) : (
              <div className={styles.logs}>
                {logs.map((log, index) => (
                  <div key={index} className={`${styles.logEntry} ${styles[log.level]}`}>
                    <span className={styles.timestamp}>{formatTimestamp(log.timestamp)}</span>
                    <span className={styles.level}>{log.level.toUpperCase()}</span>
                    <span className={styles.message}>{log.message}</span>
                  </div>
                ))}
                <div ref={logsEndRef} />
              </div>
            )}
          </div>
        </div>
      )}

      <button
        className={styles.toggle}
        onClick={toggleExpanded}
        title="Toggle system logs"
        aria-label="Toggle system logs"
      >
        {isExpanded ? '📋 Hide Logs' : '📋 Show Logs'}
        {!isExpanded && unreadCount > 0 && (
          <span className={styles.badge}>{unreadCount}</span>
        )}
      </button>
    </div>
  );
};
