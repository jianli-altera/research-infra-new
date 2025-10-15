'use client';

import { env } from '@/lib/env';
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react';

interface User {
  id: string;
  email: string;
  name: string;
}

interface AuthContextValue {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: () => void;
  logout: () => void;
  authToken: string | null;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

const TOKEN_STORAGE_KEY = 'benchmark_auth_token';
const USER_STORAGE_KEY = 'benchmark_user';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  // Verify token and extract user info
  const verifyToken = useCallback(async (token: string): Promise<User | null> => {
    try {
      const response = await fetch('/api/auth/verify-token', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ token })
      });

      if (!response.ok) {
        console.error('[AuthProvider] Token verification failed:', response.status);
        return null;
      }

      const userData = await response.json();
      return userData;
    } catch (error) {
      console.error('[AuthProvider] Error verifying token:', error);
      return null;
    }
  }, []);

  // Set token and user, persist to localStorage
  const setAuthTokenAndUser = useCallback(
    async (token: string) => {
      const userData = await verifyToken(token);

      if (userData) {
        setAuthToken(token);
        setUser(userData);
        localStorage.setItem(TOKEN_STORAGE_KEY, token);
        localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(userData));
        console.log('[AuthProvider] Successfully authenticated:', userData.email);
      } else {
        console.error('[AuthProvider] Failed to verify token');
        logout();
      }
    },
    [verifyToken]
  );

  // Login: Open popup to Shortcut auth
  const login = useCallback(() => {
    const SHORTCUT_AUTH_URL = env.NEXT_PUBLIC_SHORTCUT_AUTH_URL;

    if (!SHORTCUT_AUTH_URL) {
      console.error('[AuthProvider] NEXT_PUBLIC_SHORTCUT_AUTH_URL is not configured');
      alert(
        'Authentication is not configured. Please set NEXT_PUBLIC_SHORTCUT_AUTH_URL in .env.local'
      );
      return;
    }

    console.log('[AuthProvider] Opening auth popup...');

    const currentOrigin = window.location.origin;
    const popupUrl = `${SHORTCUT_AUTH_URL}/auth-popup?returnOrigin=${encodeURIComponent(currentOrigin)}`;
    const width = 500;
    const height = 700;
    const left = window.screenX + (window.outerWidth - width) / 2;
    const top = window.screenY + (window.outerHeight - height) / 2;

    const popup = window.open(
      popupUrl,
      'Sign In',
      `width=${width},height=${height},left=${left},top=${top}`
    );

    if (!popup) {
      console.error('[AuthProvider] Popup blocked');
      return;
    }

    // Listen for token from popup
    const handleMessage = (event: MessageEvent) => {
      // Verify origin matches Shortcut auth URL
      if (event.origin !== SHORTCUT_AUTH_URL) {
        return;
      }

      if (event.data.type === 'auth-success' && event.data.token) {
        window.removeEventListener('message', handleMessage);
        console.log('[AuthProvider] Received token from popup');
        setAuthTokenAndUser(event.data.token);
      } else if (event.data.type === 'auth-error') {
        window.removeEventListener('message', handleMessage);
        console.error('[AuthProvider] Auth error:', event.data.error);
      }
    };

    window.addEventListener('message', handleMessage);

    // Cleanup if popup closes
    const checkPopup = setInterval(() => {
      if (popup.closed) {
        clearInterval(checkPopup);
        window.removeEventListener('message', handleMessage);
        console.log('[AuthProvider] Popup closed');
      }
    }, 500);
  }, [setAuthTokenAndUser]);

  // Logout: Clear token and user
  const logout = useCallback(() => {
    setAuthToken(null);
    setUser(null);
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(USER_STORAGE_KEY);
    console.log('[AuthProvider] Logged out');
  }, []);

  // On mount: Check for existing token in localStorage
  useEffect(() => {
    const initAuth = async () => {
      const storedToken = localStorage.getItem(TOKEN_STORAGE_KEY);
      const storedUser = localStorage.getItem(USER_STORAGE_KEY);

      if (storedToken && storedUser) {
        try {
          // Verify token is still valid
          const userData = await verifyToken(storedToken);

          if (userData) {
            setAuthToken(storedToken);
            setUser(userData);
            console.log('[AuthProvider] Restored session:', userData.email);
          } else {
            // Token invalid, clear storage
            logout();
          }
        } catch (error) {
          console.error('[AuthProvider] Error restoring session:', error);
          logout();
        }
      }

      setIsLoading(false);
    };

    initAuth();
  }, [verifyToken, logout]);

  const value: AuthContextValue = {
    user,
    isAuthenticated: !!user && !!authToken,
    isLoading,
    login,
    logout,
    authToken
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
}
