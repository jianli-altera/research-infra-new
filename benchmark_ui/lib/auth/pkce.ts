/**
 * PKCE (Proof Key for Code Exchange) Utilities
 *
 * Generates and manages PKCE parameters for secure OAuth2 auth flow with auth.shortcut.ai.
 *
 * PKCE Flow:
 * 1. Client generates random code_verifier (secret, kept locally)
 * 2. Client computes code_challenge = base64url(SHA256(code_verifier))
 * 3. Client stores code_verifier in sessionStorage
 * 4. Client sends code_challenge (hash) to auth service via URL parameter
 * 5. Auth service stores code_challenge with exchange key in Redis
 * 6. After receiving exchange key, client sends code_verifier with exchange request
 * 7. Server verifies: SHA256(code_verifier) == stored code_challenge
 */

// Storage key for PKCE code_verifier
const PKCE_VERIFIER_KEY = 'benchmark_pkce_verifier';

// Code verifier length (64 chars for 384 bits of entropy with base64url)
const CODE_VERIFIER_LENGTH = 64;

// Base64url character set (used for code_verifier generation)
const BASE64URL_CHARSET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';

/**
 * Generate a random code_verifier using base64url characters
 * Uses crypto.getRandomValues for cryptographically secure randomness
 */
export function generateCodeVerifier(): string {
  const array = new Uint8Array(CODE_VERIFIER_LENGTH);
  crypto.getRandomValues(array);
  // Map each byte to a base64url character (64 characters in charset)
  return Array.from(array, (byte) => BASE64URL_CHARSET[byte % 64]).join('');
}

/**
 * Generate code_challenge from code_verifier using SHA256 + base64url
 * This is the S256 method specified in RFC 7636
 */
export async function generateCodeChallenge(codeVerifier: string): Promise<string> {
  // SHA256 hash of the verifier
  const encoder = new TextEncoder();
  const data = encoder.encode(codeVerifier);
  const hashBuffer = await crypto.subtle.digest('SHA-256', data);

  // Convert to base64url (no padding)
  const hashArray = new Uint8Array(hashBuffer);
  const base64 = btoa(String.fromCharCode(...hashArray));
  // Convert base64 to base64url: replace + with -, / with _, remove =
  return base64.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

/**
 * Store code_verifier in sessionStorage
 * SessionStorage is used because:
 * - It's cleared when the tab closes (security)
 * - It's not shared across tabs (prevents cross-tab issues)
 */
export function storeCodeVerifier(codeVerifier: string): void {
  if (typeof window === 'undefined') return;
  sessionStorage.setItem(PKCE_VERIFIER_KEY, codeVerifier);
}

/**
 * Retrieve and clear code_verifier from sessionStorage
 * Clears after retrieval to ensure single-use
 */
export function retrieveAndClearCodeVerifier(): string | null {
  if (typeof window === 'undefined') return null;

  const verifier = sessionStorage.getItem(PKCE_VERIFIER_KEY);

  if (verifier) {
    sessionStorage.removeItem(PKCE_VERIFIER_KEY);
  }

  return verifier;
}

/**
 * Generate PKCE parameters and store the verifier
 * @returns Object with code_verifier (stored locally) and code_challenge (to send to server)
 */
export async function createPkceParams(): Promise<{
  code_verifier: string;
  code_challenge: string;
}> {
  const code_verifier = generateCodeVerifier();
  const code_challenge = await generateCodeChallenge(code_verifier);
  storeCodeVerifier(code_verifier);
  return { code_verifier, code_challenge };
}

/**
 * Token pair returned from the auth service
 */
export interface TokenPair {
  accessToken: string;
  refreshToken: string;
  expiresIn: number; // seconds until access token expires
  tokenType: 'Bearer';
}

/**
 * Exchange an auth key for tokens
 *
 * @param authServiceUrl - Base URL of the auth service (e.g., 'https://auth.shortcut.ai')
 * @param exchangeKey - The exchange key received from the auth flow
 * @param code_verifier - PKCE code_verifier for verification
 * @returns Token pair with access and refresh tokens
 */
export async function exchangeKeyForTokens(
  authServiceUrl: string,
  exchangeKey: string,
  code_verifier: string | null
): Promise<TokenPair> {
  const response = await fetch(`${authServiceUrl}/auth/exchange`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({
      key: exchangeKey,
      ...(code_verifier && { code_verifier })
    })
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    const errorMessage =
      (errorData as { error?: string }).error || `Exchange failed: ${response.status}`;
    throw new Error(errorMessage);
  }

  const tokens: TokenPair = await response.json();

  if (!tokens.accessToken || !tokens.refreshToken) {
    throw new Error('Invalid token response from server');
  }

  return tokens;
}

/**
 * Refresh an access token using a refresh token
 *
 * @param authServiceUrl - Base URL of the auth service (e.g., 'https://auth.shortcut.ai')
 * @param refreshToken - The refresh token to use
 * @returns New token pair with rotated refresh token
 */
export async function refreshAccessToken(
  authServiceUrl: string,
  refreshToken: string
): Promise<TokenPair> {
  const response = await fetch(`${authServiceUrl}/auth/refresh`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify({ refreshToken })
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    const errorMessage =
      (errorData as { error?: string }).error || `Refresh failed: ${response.status}`;
    throw new Error(errorMessage);
  }

  const tokens: TokenPair = await response.json();

  if (!tokens.accessToken || !tokens.refreshToken) {
    throw new Error('Invalid token response from server');
  }

  return tokens;
}
