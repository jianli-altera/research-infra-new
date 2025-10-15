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
import { useAuth } from '@/lib/auth/AuthProvider';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';

function DevToolsPageContent() {
  const { user, isAuthenticated, isLoading, login, logout } = useAuth();
  const searchParams = useSearchParams();
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<'runs' | 'visualization' | 'scores'>('runs');
  const [sharedTests, setSharedTests] = useState<TestCase[]>([]);
  const [sharedRuns, setSharedRuns] = useState<(BenchmarkRun | LongcutBenchmarkRunHttp)[]>([]);
  const [testsLoading, setTestsLoading] = useState(true);
  const [runsLoading, setRunsLoading] = useState(true);

  // Get hours from URL params, default to 12
  const hoursFromUrl = searchParams.get('hours');
  const [hoursToFetch, setHoursToFetch] = useState(hoursFromUrl ? parseInt(hoursFromUrl) : 12);
  const [showLongcutRuns, setShowLongcutRuns] = useState(false);
  const [useLegacyLoading, setUseLegacyLoading] = useState(false);
  // Pagination state for tests
  const [testsPagination, setTestsPagination] = useState({
    currentPage: 1,
    hasNext: false,
    hasPrev: false,
    pageSize: 100
  });
  // All available tags
  const [allTags, setAllTags] = useState<string[]>([]);

  // Only allow editing for users with @altera.al email addresses
  const canEdit = user?.email?.endsWith('@altera.al') ?? false;

  // Add default hours parameter if none exists
  useEffect(() => {
    const hasHoursParam = searchParams.has('hours');
    if (!hasHoursParam) {
      const params = new URLSearchParams(searchParams.toString());
      params.set('hours', '12');
      router.replace(`?${params.toString()}`);
    }
  }, [searchParams, router]);

  // Sync hours from URL params
  useEffect(() => {
    const hoursFromUrl = searchParams.get('hours');
    if (hoursFromUrl && parseInt(hoursFromUrl) !== hoursToFetch) {
      setHoursToFetch(parseInt(hoursFromUrl));
    }
  }, [searchParams, hoursToFetch]);

  // Fetch shared data on mount
  useEffect(() => {
    fetchSharedTests(1);
    fetchSharedRuns();
    fetchAllTags();
  }, []);

  const fetchAllTags = async () => {
    try {
      const response = await fetch(`${MODAL_API_BASE_URL}/tags`, {
        cache: 'no-store'
      });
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
        tags.forEach((tag) => {
          url += `&tags=${encodeURIComponent(tag)}`;
        });
      }
      if (search && search.trim()) {
        url += `&search=${encodeURIComponent(search.trim())}`;
      }

      const response = await fetch(url, { cache: 'no-store' });
      const data = await response.json();

      // Handle new paginated response format
      if (data.pagination) {
        // New format with pagination
        setSharedTests(data.tests || []);
        setTestsPagination({
          currentPage: data.pagination.page,
          hasNext: data.pagination.has_next,
          hasPrev: data.pagination.has_prev,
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
      const url = `${MODAL_API_BASE_URL}/runs-light?hours=${hoursParam}`;

      const response = await fetch(url);

      // Check if response is ok before trying to parse JSON
      if (!response.ok) {
        const errorText = await response.text();
        console.error(`Server returned ${response.status}: ${errorText}`);
        throw new Error(`HTTP error! status: ${response.status}, message: ${errorText}`);
      }

      const data: any = await response.json();

      setSharedRuns(data as (BenchmarkRun | LongcutBenchmarkRunHttp)[]);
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

  // Show loading state while checking authentication
  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <div className="text-center">
          <div className="mx-auto mb-4 h-12 w-12 animate-spin rounded-full border-b-2 border-blue-600"></div>
          <p className="text-gray-600">Loading...</p>
        </div>
      </div>
    );
  }

  // Show login screen if not authenticated
  if (!isAuthenticated) {
    return (
      <div className="flex h-screen items-center justify-center bg-gray-50">
        <div className="max-w-md px-6 text-center">
          <h1 className="mb-4 text-3xl font-bold text-gray-900">Benchmark Dashboard</h1>
          <p className="mb-8 text-gray-600">
            Sign in with your Shortcut account to access benchmark management and grading tools.
          </p>
          <button
            onClick={login}
            className="rounded-lg bg-blue-600 px-8 py-3 font-medium text-white shadow-md transition-colors hover:bg-blue-700"
          >
            Sign In
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-screen flex-col">
      {/* Combined Header with Tabs */}
      <div className="border-b bg-white px-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-8">
            <h1 className="py-3 text-xl font-semibold text-gray-900">Benchmark Dashboard</h1>
            <nav className="flex space-x-8">
              <button
                onClick={() => setActiveTab('runs')}
                className={`border-b-2 px-1 py-3 text-sm font-medium transition-colors ${
                  activeTab === 'runs'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-gray-500 hover:border-gray-300 hover:text-gray-700'
                }`}
              >
                Runs
              </button>
              <button
                onClick={() => setActiveTab('visualization')}
                className={`border-b-2 px-1 py-3 text-sm font-medium transition-colors ${
                  activeTab === 'visualization'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-gray-500 hover:border-gray-300 hover:text-gray-700'
                }`}
              >
                Visualization
              </button>
              <button
                onClick={() => setActiveTab('scores')}
                className={`border-b-2 px-1 py-3 text-sm font-medium transition-colors ${
                  activeTab === 'scores'
                    ? 'border-blue-600 text-blue-600'
                    : 'border-transparent text-gray-500 hover:border-gray-300 hover:text-gray-700'
                }`}
              >
                Scores
              </button>
            </nav>
          </div>
          <div className="flex items-center gap-4">
            {user?.email && <span className="text-sm text-gray-600">{user.email}</span>}
            {canEdit && (
              <span className="rounded bg-green-100 px-2 py-0.5 text-xs text-green-700">
                Can Edit
              </span>
            )}
            <button
              onClick={logout}
              className="rounded-lg bg-gray-200 px-4 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-300"
            >
              Sign Out
            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 overflow-hidden">
        {activeTab === 'runs' ? (
          <div className="container mx-auto h-full overflow-y-auto px-4 py-8">
            <Suspense
              fallback={
                <div className="flex h-64 items-center justify-center">
                  <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-blue-600"></div>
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
                  fetchSharedRuns(hours)
                    .then(() => {
                      setHoursToFetch(hours);
                    })
                    .catch((error) => {
                      console.error('Failed to fetch with new hours:', error);
                    });
                }}
                showLongcutRuns={showLongcutRuns}
                onShowLongcutRunsChange={setShowLongcutRuns}
                useLegacyLoading={useLegacyLoading}
                onUseLegacyLoadingChange={setUseLegacyLoading}
                userEmail={user?.email || ''}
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
              <div className="flex h-full items-center justify-center">
                <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-blue-600"></div>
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

// Wrapper component with Suspense boundary
function DevToolsPage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-full items-center justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-b-2 border-blue-600"></div>
        </div>
      }
    >
      <DevToolsPageContent />
    </Suspense>
  );
}

export default DevToolsPage;
