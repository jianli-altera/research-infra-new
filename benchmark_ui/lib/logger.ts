import { create } from "zustand";
import * as config from "./config";

// Global flag to suppress dev logs temporarily
let suppressDevLogs = false;

// Export functions to control log suppression
export const setSuppressDevLogs = (suppress: boolean) => {
  suppressDevLogs = suppress;
};

// Session-only log store - not persisted
interface LogStore {
  logs: string[];
  addLog: (log: string) => void;
  getLogs: () => string[];
  clearLogs: () => void;
}

const useLogStore = create<LogStore>((set, get) => ({
  logs: [],

  addLog: (log: string) => {
    const MAX_LOG_LINES = 5000; // note - too large of logs can cause memory issues and issues uploading snapshots
    set((state) => ({
      logs: [...state.logs, log].slice(-MAX_LOG_LINES),
    }));
  },

  getLogs: () => {
    return get().logs;
  },

  clearLogs: () => {
    set({ logs: [] });
  },
}));

// Export functions for external use
const MAX_CHARACTERS = 1_000_000; // ~10MB
export const getSessionLogs = (maxCharacters: number = MAX_CHARACTERS) => {
  const allLogs = useLogStore.getState().getLogs();

  // Iterate from the end to get the most recent logs
  let totalCharacters = 0;
  const logsToReturn: string[] = [];

  for (let i = allLogs.length - 1; i >= 0; i--) {
    const logLength = allLogs[i].length;

    // Check if adding this log would exceed the limit
    totalCharacters += logLength;
    if (totalCharacters > maxCharacters) {
      // Early return with the logs we've collected so far
      break;
    }

    // Add this log to our collection (we'll reverse later)
    logsToReturn.push(allLogs[i]);
  }

  // Reverse to maintain chronological order
  return logsToReturn.reverse();
};

export const clearSessionLogs = () => useLogStore.getState().clearLogs();

export const devLog = (...args: any[]) => {
  // Check if logs are suppressed globally (e.g., during code execution)
  if (suppressDevLogs) {
    return;
  }

  if (config.shouldLog()) {
    console.log(...args);
  }
  // Format log message with timestamp
  const timestamp = new Date().toISOString();
  const logMessage = `[${timestamp}] ${args
    .map((arg) => (typeof arg === "object" ? JSON.stringify(arg) : String(arg)))
    .join(" ")}`;

  // Add to session log store
  useLogStore.getState().addLog(logMessage);
};

export const serverLog = (...args: any[]) => {
  console.log(...args);
};

/**
 * Create a simple time logger that shows both total elapsed and delta time
 * @param label - Optional label for the logs
 * @returns A function that logs with elapsed time
 *
 * @example
 * const logTime = createTimeLogger('MyOperation');
 * logTime('Starting process');      // [0.000s | +0.000s] Starting process
 * // ... do work ...
 * logTime('Halfway done');          // [1.234s | +1.234s] Halfway done
 * logTime('Process complete');      // [2.567s | +1.333s] Process complete
 */
export const createTimeLogger = (label?: string) => {
  const startTime = Date.now();
  let lastLogTime = startTime;

  return (message: string) => {
    const currentTime = Date.now();
    const elapsed = ((currentTime - startTime) / 1000).toFixed(2);
    const delta = ((currentTime - lastLogTime) / 1000).toFixed(2);
    lastLogTime = currentTime;

    const timePrefix = `[${elapsed}s | +${delta}s]`;
    const fullPrefix = label ? `${timePrefix} [${label}]` : timePrefix;
    devLog(`${fullPrefix} ${message}`);
  };
};
