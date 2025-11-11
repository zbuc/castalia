/**
 * Authentication context and provider.
 */

import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import type { UserInfo } from '../types';
import { useCurrentUser, useDevLogin, useLogout } from '../api/hooks';

interface AuthContextType {
  user: UserInfo | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: () => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

interface AuthProviderProps {
  children: ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const [user, setUser] = useState<UserInfo | null>(null);

  // Try to get user from localStorage on mount
  useEffect(() => {
    const storedUser = localStorage.getItem('user');
    if (storedUser) {
      try {
        setUser(JSON.parse(storedUser));
      } catch (e) {
        localStorage.removeItem('user');
      }
    }
  }, []);

  // Fetch current user if we have a token
  const { data: currentUser, isLoading: isLoadingUser } = useCurrentUser();
  const devLoginMutation = useDevLogin();
  const logoutMutation = useLogout();

  useEffect(() => {
    if (currentUser) {
      setUser(currentUser);
      localStorage.setItem('user', JSON.stringify(currentUser));
    }
  }, [currentUser]);

  const login = () => {
    // In development mode, use dev login
    devLoginMutation.mutate(undefined, {
      onSuccess: (data) => {
        setUser(data.user);
      },
    });
  };

  const logout = () => {
    logoutMutation.mutate(undefined, {
      onSuccess: () => {
        setUser(null);
      },
    });
  };

  const value: AuthContextType = {
    user,
    isAuthenticated: !!user,
    isLoading: isLoadingUser || devLoginMutation.isPending || logoutMutation.isPending,
    login,
    logout,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
