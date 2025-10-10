/**
 * DevTools Main Dashboard
 * Consolidated dashboard with tabs for benchmark management and visualization
 */

'use client';

import { BenchmarkDashboard } from '@/components/devtools/BenchmarkDashboard';
import { RunVisualization } from '@/components/devtools/RunVisualization';
import { ScoreVisualization } from '@/components/devtools/ScoreVisualization';
import type {
  BenchmarkRun,
  LongcutBenchmarkRunHttp,
  TestCase
} from '@/components/devtools/benchmark-types';
import { MODAL_API_BASE_URL } from '@/components/devtools/benchmark-types';
import { Suspense, useEffect, useState } from 'react';

function DevToolsPage() {
  const [activeTab, setActiveTab] = useState<'runs' | 'visualization' | 'scores'>('runs');
  const [sharedTests, setSharedTests] = useState<TestCase[]>([]);
  const [sharedRuns, setSharedRuns] = useState<(BenchmarkRun | LongcutBenchmarkRunHttp)[]>([]);
  const [testsLoading, setTestsLoading] = useState(true);
  const [runsLoading, setRunsLoading] = useState(true);
  const [hoursToFetch, setHoursToFetch] = useState(12);
  const [showLongcutRuns, setShowLongcutRuns] = useState(false);
  // Pagination state for tests
  const [testsPagination, setTestsPagination] = useState({
    currentPage: 1,
    totalPages: 1,
    totalCount: 0,
    pageSize: 100
  });
  // All available tags
  const [allTags, setAllTags] = useState<string[]>([]);

  // In dev, allow editing. In production, rely on Vercel deployment protection
  const canEdit = process.env.NODE_ENV === 'development' || true;

  // Fetch shared data on mount
  useEffect(() => {
    fetchSharedTests(1);
    fetchSharedRuns();
    fetchAllTags();
  }, []);

  const fetchAllTags = async () => {
    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/tags`, { cache: 'no-store' });
      const tags = await response.json();
      setAllTags(tags || []);
    } catch (error) {
      console.error('Error loading tags:', error);
      setAllTags([]);
    }
  };

  const fetchSharedTests = async (page: number = 1, tags?: string[], search?: string) => {
    try {
      setTestsLoading(true);
      // Build query params
      let url = `${MODAL_API_BASE_URL}/benchmark/tasks?page=${page}&page_size=100`;
      if (tags && tags.length > 0) {
        tags.forEach(tag => {
          url += `&tags=${encodeURIComponent(tag)}`;
        });
      }
      if (search && search.trim()) {
        url += `&search=${encodeURIComponent(search.trim())}`;
      }
      
      const response = await fetch(url, { cache: 'no-store' });
      const data = await response.json();
      
      console.log('Fetched tests data:', data); // Debug log
      
      // Handle new paginated response format
      if (data.pagination) {
        // New format with pagination
        setSharedTests(data.tests || []);
        setTestsPagination({
          currentPage: data.pagination.page,
          totalPages: data.pagination.total_pages,
          totalCount: data.pagination.total_count,
          pageSize: data.pagination.page_size
        });
      } else if (Array.isArray(data)) {
        // Fallback for old response format (array directly)
        setSharedTests(data);
      } else {
        console.error('Unexpected data format:', data);
        setSharedTests([]);
      }
    } catch (error) {
      console.error('Error loading test cases:', error);
    } finally {
      setTestsLoading(false);
    }
  };

  const fetchSharedRuns = async (hours?: number) => {
    const hoursParam = hours ?? hoursToFetch;
    try {
      setRunsLoading(true);

      // Choose endpoint based on useLegacyLoading
      const url =`${MODAL_API_BASE_URL}/runs-light?hours=${hoursParam}`;

      const response = await fetch(url);

      // Check if response is ok before trying to parse JSON
      if (!response.ok) {
        const errorText = await response.text();
        console.error(`Server returned ${response.status}: ${errorText}`);
        throw new Error(`HTTP error! status: ${response.status}, message: ${errorText}`);
      }

      const data: any = await response.json();

      setSharedRuns(data as (BenchmarkRun | LongcutBenchmarkRunHttp)[]);
      console.log(data);
    } catch (error) {
      console.error('Failed to fetch benchmark runs:', error);
      // Show a more helpful error message
      if (error instanceof SyntaxError) {
        console.error(
          'Response was not valid JSON. The server might be returning an error message.'
        );
      }
      throw error; // Re-throw to allow caller to handle
    } finally {
      setRunsLoading(false);
    }
  };

  // Note: We don't need a useEffect for hoursToFetch changes because
  // the onHoursChange handler in BenchmarkDashboard handles the fetch

  // Add new function to fetch a specific run by ID
  const fetchSpecificRun = async (runId: string): Promise<BenchmarkRun | null> => {
    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/runs/${runId}`);
      if (response.ok) {
        const runData: BenchmarkRun = await response.json();

        // Add to sharedRuns if not already present
        setSharedRuns((prevRuns) => {
          const existingIndex = prevRuns.findIndex((r) => {
            // Check if it's a shortcut run and compare run_id
            if ('run_id' in r && 'run_id' in runData) {
              return r.run_id === runData.run_id;
            }
            return false;
          });
          if (existingIndex === -1) {
            // Add new run at the beginning of the list
            return [runData, ...prevRuns];
          } else {
            // Update existing run
            const updatedRuns = [...prevRuns];
            updatedRuns[existingIndex] = runData;
            return updatedRuns;
          }
        });

        return runData;
      } else {
        console.error(`Failed to fetch run ${runId}`);
        return null;
      }
    } catch (error) {
      console.error(`Error fetching run ${runId}:`, error);
      return null;
    }
  };

  return (
    <div className="h-screen flex flex-col">
      {/* Combined Header with Tabs */}
      <div className="border-b bg-white px-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-8">
            <h1 className="text-xl font-semibold text-gray-900 py-3">Benchmark Dashboard</h1>
            <nav className="flex space-x-8">
              <button
                onClick={() => setActiveTab('runs')}
                className={`py-3 px-1 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === 'runs'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                }`}
              >
                Runs
              </button>
              <button
                onClick={() => setActiveTab('visualization')}
                className={`py-3 px-1 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === 'visualization'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                }`}
              >
                Visualization
              </button>
              <button
                onClick={() => setActiveTab('scores')}
                className={`py-3 px-1 border-b-2 font-medium text-sm transition-colors ${
                  activeTab === 'scores'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                }`}
              >
                Scores
              </button>
            </nav>
          </div>
          <div className="flex items-center gap-4">
            {canEdit && (
              <span className="ml-2 px-2 py-0.5 bg-green-100 text-green-700 rounded text-xs">
                Can Edit
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 overflow-hidden">
        {activeTab === 'runs' ? (
          <div className="container mx-auto py-8 px-4 h-full overflow-y-auto">
            <Suspense
              fallback={
                <div className="flex items-center justify-center h-64">
                  <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
                </div>
              }
            >
              <BenchmarkDashboard
                initialTests={sharedTests}
                initialRuns={sharedRuns}
                testsLoading={testsLoading}
                runsLoading={runsLoading}
                onTestsUpdate={() => fetchSharedTests(testsPagination.currentPage)}
                onRunsUpdate={fetchSharedRuns}
                onFetchSpecificRun={fetchSpecificRun}
                canEdit={canEdit}
                hoursToFetch={hoursToFetch}
                onHoursChange={(hours) => {
                  // Fetch first with new hours, then update state
                  fetchSharedRuns(hours).then(() => {
                    setHoursToFetch(hours);
                  }).catch((error) => {
                    console.error('Failed to fetch with new hours:', error);
                  });
                }}
                showLongcutRuns={showLongcutRuns}
                onShowLongcutRunsChange={setShowLongcutRuns}
                userEmail={''}
                // Pagination props
                testsPagination={testsPagination}
                onTestsPageChange={fetchSharedTests}
                // Tags
                allTags={allTags}
                onTagsUpdate={fetchAllTags}
              />
            </Suspense>
          </div>
        ) : activeTab === 'visualization' ? (
          <div className="h-full overflow-y-auto">
            <RunVisualization
              initialRuns={sharedRuns.filter(
                (run): run is BenchmarkRun =>
                  'run_id' in run && (!('type' in run) || run.type === 'shortcut')
              )}
            />
          </div>
        ) : (
          <Suspense
            fallback={
              <div className="flex items-center justify-center h-full">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
              </div>
            }
          >
            <ScoreVisualization
              initialTests={sharedTests}
              initialRuns={sharedRuns.filter(
                (run): run is BenchmarkRun =>
                  'run_id' in run && (!('type' in run) || run.type === 'shortcut')
              )}
            />
          </Suspense>
        )}
      </div>
    </div>
  );
}

export default DevToolsPage;
