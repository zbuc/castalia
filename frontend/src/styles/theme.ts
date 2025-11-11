/**
 * Theme configuration - VS Code dark theme colors.
 */

export const theme = {
  colors: {
    // Background colors
    bg: {
      primary: '#1e1e1e',
      secondary: '#252526',
      tertiary: '#2d2d30',
      hover: '#3e3e42',
    },
    // Text colors
    text: {
      primary: '#d4d4d4',
      secondary: '#858585',
      accent: '#4ec9b0',
      warning: '#cca700',
      error: '#f48771',
      link: '#4ec9b0',
    },
    // Border colors
    border: {
      primary: '#3e3e42',
      accent: '#4ec9b0',
    },
    // Severity colors
    severity: {
      critical: { bg: '#3e0e0e', text: '#ff6b6b' },
      high: { bg: '#5a1e1e', text: '#f14c4c' },
      medium: { bg: '#5a4d0a', text: '#cca700' },
      low: { bg: '#3e3e42', text: '#858585' },
    },
    // Decision colors
    decision: {
      relevant: { bg: '#5a1e1e', text: '#f14c4c' },
      irrelevant: { bg: '#3e3e42', text: '#858585' },
      mitigated: { bg: '#1e4d2b', text: '#4ec9b0' },
    },
    // Button colors
    button: {
      primary: { bg: '#4ec9b0', text: '#1e1e1e', hover: '#5fd9ba' },
      secondary: { bg: '#3e3e42', text: '#858585', hover: '#4e4e52' },
      success: { bg: '#16825d', text: '#ffffff', hover: '#1a9870' },
    },
  },
  spacing: {
    xs: '4px',
    sm: '8px',
    md: '12px',
    lg: '20px',
    xl: '30px',
  },
  borderRadius: {
    sm: '3px',
    md: '4px',
  },
  fontSize: {
    xs: '11px',
    sm: '12px',
    base: '13px',
    md: '14px',
    lg: '16px',
  },
  fontFamily: {
    mono: "'SF Mono', 'Monaco', 'Cascadia Code', monospace",
  },
};

export type Theme = typeof theme;
