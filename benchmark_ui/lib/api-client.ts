/**
 * Authenticated API client utility
 * Automatically includes Authorization header with Bearer token from session storage
 */

const TOKEN_STORAGE_KEY = 'benchmark_auth_token';

/**
 * Make an authenticated fetch request
 * Automatically includes the auth token from session storage if available
 */
export async function authenticatedFetch(url: string, options?: RequestInit): Promise<Response> {
  const token = typeof window !== 'undefined' ? localStorage.getItem(TOKEN_STORAGE_KEY) : null;

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options?.headers as Record<string, string>)
  };

  // Add Authorization header if token exists
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  return fetch(url, {
    ...options,
    headers
  });
}
