/**
 * Simplified application configuration constants
 * For the standalone benchmark UI
 */

export const isBrowser = () => {
  return typeof window !== 'undefined';
};

export const isDevMode = () => {
  return process.env.NODE_ENV === 'development';
};

export const shouldLog = () => {
  return isDevMode();
};
