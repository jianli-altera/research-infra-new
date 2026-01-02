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
import { createPkceParams, exchangeKeyForTokens, retrieveAndClearCodeVerifier } from './pkce';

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

  // Extract user info from token and set auth state
  const setAuthFromToken = useCallback((token: string) => {
    const payload = decodeJwtPayload(token);
    if (!payload) {
      console.error('[AuthProvider] Failed to decode token');
      return false;
    }

    const userData: User = {
      id: (payload.sub as string) || '',
      email: (payload.email as string) || '',
      name: (payload.name as string) || ''
    };

    setAuthToken(token);
    setUser(userData);
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
    localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(userData));
    console.log('[AuthProvider] Successfully authenticated:', userData.email);
    return true;
  }, []);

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

          // Use the access token
          setAuthFromToken(tokens.accessToken);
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
  }, [setAuthFromToken]);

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
          // Decode token to verify it's still valid format
          const payload = decodeJwtPayload(storedToken);

          if (payload) {
            // Check expiration
            const exp = payload.exp as number | undefined;
            if (exp && Date.now() / 1000 > exp) {
              console.log('[AuthProvider] Token expired, clearing session');
              logout();
            } else {
              setAuthToken(storedToken);
              setUser(JSON.parse(storedUser));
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
  }, [logout]);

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
