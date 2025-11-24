'use client';

import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { Input } from '@/components/ui/input';
import { authenticatedFetch } from '@/lib/api-client';
import { Save } from 'lucide-react';
import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts';
import type { ModalFunctionDetailsResponse, ModalFunctionStats } from './benchmark-types';
import { MODAL_API_BASE_URL as DEFAULT_API_URL } from './benchmark-types';

interface HistoricalDataPoint {
  timestamp: Date;
  [key: string]: Date | number; // Dynamic keys for each function's backlog/runners
}

interface DebugSidebarProps {
  defaultApiUrl?: string;
  onApiUrlChange?: (newUrl: string) => void;
}

export function DebugSidebar({
  defaultApiUrl = DEFAULT_API_URL,
  onApiUrlChange
}: DebugSidebarProps) {
  const [apiUrl, setApiUrl] = useState(defaultApiUrl);
  const [editedApiUrl, setEditedApiUrl] = useState(defaultApiUrl);
  const [isPolling, setIsPolling] = useState(false);
  const [functionStats, setFunctionStats] = useState<Record<string, ModalFunctionStats>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [historicalData, setHistoricalData] = useState<HistoricalDataPoint[]>([]);

  // Process incoming function details data
  const processFunctionDetails = (data: ModalFunctionDetailsResponse, addToHistory: boolean) => {
    setFunctionStats(data.functions || {});
    setErrors(data.errors || {});

    // Add data point to history if polling or explicitly requested
    if (addToHistory) {
      const timestamp = new Date();
      const dataPoint: HistoricalDataPoint = { timestamp };

      // Add backlog and runners for each function
      Object.entries(data.functions || {}).forEach(([name, stats]) => {
        dataPoint[`${name}_backlog`] = stats.backlog;
        dataPoint[`${name}_runners`] = stats.num_total_runners;
      });

      setHistoricalData((prev) => [...prev, dataPoint]);
    }
  };

  // Fetch function details once (for initial load or when not streaming)
  const fetchFunctionDetails = async (addToHistory: boolean = false) => {
    try {
      const response = await authenticatedFetch(`${apiUrl}/modal-function-details`);
      if (response.ok) {
        const data: ModalFunctionDetailsResponse = await response.json();
        processFunctionDetails(data, addToHistory);
      } else {
        console.error('Failed to fetch function details:', response.statusText);
        setErrors({ fetch: `HTTP ${response.status}: ${response.statusText}` });
      }
    } catch (error) {
      console.error('Error fetching function details:', error);
      setErrors({ fetch: String(error) });
    }
  };

  // Fetch once on mount
  useEffect(() => {
    fetchFunctionDetails(false);
  }, [apiUrl]);

  // SSE streaming effect
  useEffect(() => {
    if (!isPolling) {
      return;
    }

    let eventSource: EventSource | null = null;

    try {
      // Connect to SSE endpoint
      eventSource = new EventSource(`${apiUrl}/modal-function-details/stream`);

      eventSource.onmessage = (event) => {
        try {
          const data: ModalFunctionDetailsResponse = JSON.parse(event.data);

          // Check if this is a close message
          if ('status' in data && data.status === 'closed') {
            return;
          }

          processFunctionDetails(data, true);
        } catch (error) {
          console.error('Error parsing SSE data:', error);
          setErrors({ sse: 'Failed to parse server data' });
        }
      };

      eventSource.onerror = (error) => {
        console.error('SSE connection error:', error);
        setErrors({ sse: 'Connection lost, retrying...' });
        // EventSource automatically reconnects on error
      };

      eventSource.onopen = () => {
        // Clear any previous SSE errors when connection is established
        setErrors((prev) => {
          const { sse, ...rest } = prev;
          return rest;
        });
      };
    } catch (error) {
      console.error('Failed to create EventSource:', error);
      setErrors({ sse: String(error) });
    }

    // Cleanup on unmount or when polling stops
    return () => {
      if (eventSource) {
        eventSource.close();
      }
    };
  }, [isPolling, apiUrl]);

  // Clear historical data when polling stops
  useEffect(() => {
    if (!isPolling) {
      setHistoricalData([]);
    }
  }, [isPolling]);

  // Save API URL
  const handleSaveApiUrl = () => {
    setApiUrl(editedApiUrl);
    setHistoricalData([]); // Clear history when changing URL
    // Notify parent component of URL change
    if (onApiUrlChange) {
      onApiUrlChange(editedApiUrl);
    }
  };

  // Consistent colors for all functions
  const functionNames = Object.keys(functionStats);
  const runningColor = '#3b82f6'; // blue for running/runners
  const backlogColor = '#f59e0b'; // amber for backlog

  return (
    <div className="flex h-screen flex-col overflow-y-auto border-r bg-white p-4">
      {/* Header */}
      <div className="mb-4 border-b pb-4">
        <h2 className="text-lg font-semibold">Debug Panel</h2>
      </div>
      {/* API URL Configuration */}
      <div className="mb-6 space-y-2">
        <label className="text-sm font-medium">API URL</label>
        <div className="flex gap-2">
          <Input
            value={editedApiUrl}
            onChange={(e) => setEditedApiUrl(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && editedApiUrl !== apiUrl) {
                handleSaveApiUrl();
              }
            }}
            placeholder="Enter API URL"
            className="h-9 flex-1"
          />
          <Button
            onClick={handleSaveApiUrl}
            disabled={editedApiUrl === apiUrl}
            variant="outline"
            className="h-9"
          >
            <Save className="h-4 w-4" />
          </Button>
        </div>
        <p className="text-xs text-gray-500">Current: {apiUrl}</p>
      </div>

      {/* Streaming Control */}
      <div className="mb-4 flex items-center space-x-2">
        <Checkbox
          id="polling"
          checked={isPolling}
          onCheckedChange={(checked) => setIsPolling(checked === true)}
        />
        <label
          htmlFor="polling"
          className="text-sm leading-none font-medium peer-disabled:cursor-not-allowed peer-disabled:opacity-70"
        >
          Enable live streaming (SSE)
        </label>
      </div>

      {/* Function Stats */}
      <div className="mb-6 space-y-3">
        <h3 className="text-sm font-semibold">Modal Functions</h3>

        {Object.keys(functionStats).length === 0 && Object.keys(errors).length === 0 && (
          <p className="text-sm text-gray-500">
            {isPolling ? 'Loading...' : 'Enable streaming to see stats'}
          </p>
        )}

        {Object.keys(errors).length > 0 && (
          <div className="rounded-md bg-red-50 p-3 text-xs text-red-700">
            <div className="font-semibold">Errors:</div>
            {Object.entries(errors).map(([key, error]) => (
              <div key={key}>
                {key}: {error}
              </div>
            ))}
          </div>
        )}

        {functionNames.map((name) => {
          const stats = functionStats[name];

          // Get historical data for this function
          const functionChartData = historicalData.map((point) => ({
            time: point.timestamp.toLocaleTimeString(),
            running: point[`${name}_runners`] as number,
            backlog: point[`${name}_backlog`] as number
          }));

          // Calculate time span in seconds
          const timeSpanSeconds =
            historicalData.length > 0
              ? Math.round(
                  (historicalData[historicalData.length - 1].timestamp.getTime() -
                    historicalData[0].timestamp.getTime()) /
                    1000
                )
              : 0;

          return (
            <div key={name} className="mb-4 rounded-md border p-3">
              <div className="flex gap-4">
                {/* Left column: Function name and badges */}
                <div className="flex min-w-[140px] flex-col gap-2">
                  <div className="text-sm font-medium">{name}</div>
                  <div className="flex flex-col gap-1">
                    <div className="flex items-center gap-2">
                      <div className="h-3 w-3 rounded" style={{ backgroundColor: runningColor }} />
                      <span className="text-xs text-gray-600">
                        Running: {stats.num_total_runners}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="h-3 w-3 rounded" style={{ backgroundColor: backlogColor }} />
                      <span className="text-xs text-gray-600">Backlog: {stats.backlog}</span>
                    </div>
                  </div>
                </div>

                {/* Right column: Chart */}
                {functionChartData.length > 0 && (
                  <div className="flex flex-1 flex-col">
                    <div className="h-[100px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={functionChartData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                          <XAxis dataKey="time" hide />
                          <YAxis tick={{ fontSize: 9 }} width={30} />
                          <Tooltip />
                          <Line
                            type="monotone"
                            dataKey="running"
                            stroke={runningColor}
                            strokeWidth={2}
                            dot={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="backlog"
                            stroke={backlogColor}
                            strokeWidth={2}
                            dot={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                    <p className="mt-1 text-center text-xs text-gray-500">
                      last {timeSpanSeconds}s
                    </p>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
