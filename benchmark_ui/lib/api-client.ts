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

  // Check if body is FormData - if so, don't set Content-Type (browser will set it with boundary)
  const isFormData = options?.body instanceof FormData;

  const headers: Record<string, string> = {
    // Only set Content-Type for non-FormData requests
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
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

/**
 * Get the auth token from localStorage
 */
export function getAuthToken(): string | null {
  return typeof window !== 'undefined' ? localStorage.getItem(TOKEN_STORAGE_KEY) : null;
}

/**
 * Add authentication token to a URL as a query parameter.
 * This allows opening files directly in new tabs without blob URLs.
 */
export function getAuthenticatedUrl(url: string): string {
  const token = getAuthToken();
  if (!token) return url;

  const separator = url.includes('?') ? '&' : '?';
  return `${url}${separator}token=${encodeURIComponent(token)}`;
}
