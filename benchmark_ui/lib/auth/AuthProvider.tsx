'use client';

import { env } from '@/lib/env';
import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState
} from 'react';
import {
  createPkceParams,
  exchangeKeyForTokens,
  refreshAccessToken,
  retrieveAndClearCodeVerifier,
  TokenPair
} from './pkce';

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
const REFRESH_TOKEN_STORAGE_KEY = 'benchmark_refresh_token';
const TOKEN_EXPIRY_STORAGE_KEY = 'benchmark_token_expiry';
const USER_STORAGE_KEY = 'benchmark_user';

// Refresh 5 minutes before expiry
const REFRESH_BUFFER_MS = 5 * 60 * 1000;

/**
 * Decode JWT payload without verification (for extracting user info)
 * The token will be verified by the Modal backend
 */
function decodeJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;

    const payload = parts[1];
    // Base64url decode
    const base64 = payload.replace(/-/g, '+').replace(/_/g, '/');
    const jsonStr = atob(base64);
    return JSON.parse(jsonStr);
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  // Track popup for cleanup
  const popupRef = useRef<Window | null>(null);
  const messageListenerRef = useRef<((event: MessageEvent) => void) | null>(null);
  const refreshTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Track if user has logged out to prevent race conditions with in-flight refresh
  const isLoggedOutRef = useRef(false);

  // Clear refresh timer
  const clearRefreshTimer = useCallback(() => {
    if (refreshTimerRef.current) {
      clearTimeout(refreshTimerRef.current);
      refreshTimerRef.current = null;
    }
  }, []);

  // Perform token refresh
  const doRefresh = useCallback(async (): Promise<boolean> => {
    const AUTH_SERVICE_URL = env.NEXT_PUBLIC_AUTH_SERVICE_URL;
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);

    if (!AUTH_SERVICE_URL || !refreshToken) {
      console.log('[AuthProvider] Cannot refresh: missing service URL or refresh token');
      return false;
    }

    try {
      console.log('[AuthProvider] Refreshing access token...');
      const tokens = await refreshAccessToken(AUTH_SERVICE_URL, refreshToken);

      // Check if user logged out while refresh was in-flight
      if (isLoggedOutRef.current) {
        console.log('[AuthProvider] User logged out during refresh, discarding tokens');
        return false;
      }

      // Decode new token for user info (in case it changed)
      const payload = decodeJwtPayload(tokens.accessToken);
      const userData: User | null = payload
        ? {
            id: (payload.sub as string) || '',
            email: (payload.email as string) || '',
            name: (payload.name as string) || ''
          }
        : null;

      // Update stored tokens
      const expiresAt = Date.now() + tokens.expiresIn * 1000;
      localStorage.setItem(TOKEN_STORAGE_KEY, tokens.accessToken);
      localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, tokens.refreshToken);
      localStorage.setItem(TOKEN_EXPIRY_STORAGE_KEY, expiresAt.toString());
      if (userData) {
        localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(userData));
      }

      setAuthToken(tokens.accessToken);
      if (userData) {
        setUser(userData);
      }
      console.log('[AuthProvider] Token refreshed successfully');
      return true;
    } catch (error) {
      console.error('[AuthProvider] Token refresh failed:', error);
      return false;
    }
  }, []);

  // Clear auth state (used by scheduleRefresh on failure)
  const clearAuthState = useCallback(() => {
    isLoggedOutRef.current = true;
    clearRefreshTimer();
    setAuthToken(null);
    setUser(null);
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    localStorage.removeItem(TOKEN_EXPIRY_STORAGE_KEY);
    localStorage.removeItem(USER_STORAGE_KEY);
    console.log('[AuthProvider] Auth state cleared');
  }, [clearRefreshTimer]);

  // Schedule token refresh before expiry
  const scheduleRefresh = useCallback(
    (expiresAt: number) => {
      clearRefreshTimer();

      const refreshAt = expiresAt - REFRESH_BUFFER_MS;
      const delay = refreshAt - Date.now();

      if (delay <= 0) {
        // Token already needs refresh
        console.log('[AuthProvider] Token needs immediate refresh');
        doRefresh().then((success) => {
          if (success) {
            const newExpiry = localStorage.getItem(TOKEN_EXPIRY_STORAGE_KEY);
            if (newExpiry) {
              scheduleRefresh(parseInt(newExpiry, 10));
            }
          } else {
            // Refresh failed - clear auth state to force re-login
            clearAuthState();
          }
        });
        return;
      }

      console.log(
        '[AuthProvider] Scheduling token refresh in',
        Math.round(delay / 1000 / 60),
        'minutes'
      );
      refreshTimerRef.current = setTimeout(async () => {
        const success = await doRefresh();
        if (success) {
          const newExpiry = localStorage.getItem(TOKEN_EXPIRY_STORAGE_KEY);
          if (newExpiry) {
            scheduleRefresh(parseInt(newExpiry, 10));
          }
        } else {
          // Refresh failed - clear auth state to force re-login
          clearAuthState();
        }
      }, delay);
    },
    [clearRefreshTimer, doRefresh, clearAuthState]
  );

  // Store tokens and set auth state
  const setAuthFromTokens = useCallback(
    (tokens: TokenPair) => {
      const payload = decodeJwtPayload(tokens.accessToken);
      if (!payload) {
        console.error('[AuthProvider] Failed to decode token');
        return false;
      }

      const userData: User = {
        id: (payload.sub as string) || '',
        email: (payload.email as string) || '',
        name: (payload.name as string) || ''
      };

      const expiresAt = Date.now() + tokens.expiresIn * 1000;

      // Reset logged out flag on successful auth
      isLoggedOutRef.current = false;

      setAuthToken(tokens.accessToken);
      setUser(userData);
      localStorage.setItem(TOKEN_STORAGE_KEY, tokens.accessToken);
      localStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, tokens.refreshToken);
      localStorage.setItem(TOKEN_EXPIRY_STORAGE_KEY, expiresAt.toString());
      localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(userData));

      console.log('[AuthProvider] Successfully authenticated:', userData.email);

      // Schedule refresh before expiry
      scheduleRefresh(expiresAt);

      return true;
    },
    [scheduleRefresh]
  );

  // Login: Open popup to auth.shortcut.ai
  const login = useCallback(async () => {
    const AUTH_SERVICE_URL = env.NEXT_PUBLIC_AUTH_SERVICE_URL;

    if (!AUTH_SERVICE_URL) {
      console.error('[AuthProvider] NEXT_PUBLIC_AUTH_SERVICE_URL is not configured');
      alert('Authentication is not configured. Please set NEXT_PUBLIC_AUTH_SERVICE_URL.');
      return;
    }

    console.log('[AuthProvider] Opening auth popup...');

    // Generate PKCE parameters
    const { code_challenge } = await createPkceParams();

    const currentOrigin = window.location.origin;

    // Build popup URL for auth.shortcut.ai
    const url = new URL('/', AUTH_SERVICE_URL);
    url.searchParams.set('mode', 'popup');
    url.searchParams.set('origin', currentOrigin);
    url.searchParams.set('code_challenge', code_challenge);

    const popupUrl = url.toString();
    const width = 500;
    const height = 600;
    const left = window.screenX + (window.outerWidth - width) / 2;
    const top = window.screenY + (window.outerHeight - height) / 2;

    const popup = window.open(
      popupUrl,
      'Sign In',
      `width=${width},height=${height},left=${left},top=${top}`
    );

    if (!popup) {
      console.error('[AuthProvider] Popup blocked');
      alert('Popup was blocked. Please allow popups for this site.');
      return;
    }

    popupRef.current = popup;

    // Cleanup function
    const cleanup = () => {
      if (messageListenerRef.current) {
        window.removeEventListener('message', messageListenerRef.current);
        messageListenerRef.current = null;
      }
      popupRef.current = null;
    };

    // Listen for postMessage from auth service
    const handleMessage = async (event: MessageEvent) => {
      // Verify origin matches auth service
      if (event.origin !== AUTH_SERVICE_URL) {
        return;
      }

      const data = event.data;

      // Handle auth success with exchange key
      if (data?.type === 'auth_success' && data?.key) {
        console.log('[AuthProvider] Received exchange key from auth');
        cleanup();
        popup.close();

        try {
          // Retrieve code_verifier for PKCE
          const code_verifier = retrieveAndClearCodeVerifier();

          // Exchange key for tokens
          const tokens = await exchangeKeyForTokens(AUTH_SERVICE_URL, data.key, code_verifier);

          console.log('[AuthProvider] Token exchange successful');

          // Store all tokens and schedule refresh
          setAuthFromTokens(tokens);
        } catch (err) {
          console.error('[AuthProvider] Token exchange failed:', err);
          alert('Authentication failed. Please try again.');
        }
        return;
      }

      // Handle auth error
      if (data?.type === 'auth_error') {
        console.error('[AuthProvider] Auth error:', data.error);
        cleanup();
        popup.close();
        alert(`Authentication failed: ${data.error || 'Unknown error'}`);
        return;
      }
    };

    messageListenerRef.current = handleMessage;
    window.addEventListener('message', handleMessage);

    // Check for popup closure
    const checkPopup = setInterval(() => {
      if (popup.closed) {
        console.log('[AuthProvider] Popup closed');
        clearInterval(checkPopup);
        cleanup();
      }
    }, 500);
  }, [setAuthFromTokens]);

  // Logout: Clear token and user
  const logout = useCallback(() => {
    isLoggedOutRef.current = true;
    clearRefreshTimer();
    setAuthToken(null);
    setUser(null);
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    localStorage.removeItem(TOKEN_EXPIRY_STORAGE_KEY);
    localStorage.removeItem(USER_STORAGE_KEY);
    console.log('[AuthProvider] Logged out');
  }, [clearRefreshTimer]);

  // On mount: Check for existing token in localStorage
  useEffect(() => {
    const initAuth = async () => {
      const storedToken = localStorage.getItem(TOKEN_STORAGE_KEY);
      const storedRefreshToken = localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
      const storedExpiry = localStorage.getItem(TOKEN_EXPIRY_STORAGE_KEY);
      const storedUser = localStorage.getItem(USER_STORAGE_KEY);

      if (storedToken && storedUser) {
        try {
          // Decode token to verify it's still valid format
          const payload = decodeJwtPayload(storedToken);

          if (payload) {
            // Check expiration
            const exp = payload.exp as number | undefined;
            const isExpired = exp && Date.now() / 1000 > exp;

            if (isExpired && storedRefreshToken) {
              // Access token expired but we have a refresh token - try to refresh
              console.log('[AuthProvider] Access token expired, attempting refresh...');
              const success = await doRefresh();
              if (success) {
                const newToken = localStorage.getItem(TOKEN_STORAGE_KEY);
                const newExpiry = localStorage.getItem(TOKEN_EXPIRY_STORAGE_KEY);
                if (newToken && newExpiry) {
                  isLoggedOutRef.current = false;
                  setAuthToken(newToken);
                  setUser(JSON.parse(storedUser));
                  scheduleRefresh(parseInt(newExpiry, 10));
                  console.log('[AuthProvider] Session restored via refresh');
                }
              } else {
                console.log('[AuthProvider] Refresh failed, clearing session');
                logout();
              }
            } else if (isExpired) {
              // No refresh token, just logout
              console.log('[AuthProvider] Token expired, clearing session');
              logout();
            } else {
              // Token still valid
              isLoggedOutRef.current = false;
              setAuthToken(storedToken);
              setUser(JSON.parse(storedUser));

              // Schedule refresh using stored expiry or token exp
              const expiresAt = storedExpiry
                ? parseInt(storedExpiry, 10)
                : exp
                  ? exp * 1000
                  : Date.now() + 3600 * 1000;
              scheduleRefresh(expiresAt);
              console.log('[AuthProvider] Restored session');
            }
          } else {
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

    // Cleanup refresh timer on unmount
    return () => {
      clearRefreshTimer();
    };
  }, [logout, doRefresh, scheduleRefresh, clearRefreshTimer]);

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
