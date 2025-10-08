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
import { signIn, signOut, useSession } from '@/lib/auth-client';
import { Suspense, useEffect, useState } from 'react';

function DevToolsPage() {
  const [activeTab, setActiveTab] = useState<'runs' | 'visualization' | 'scores'>('runs');
  const [sharedTests, setSharedTests] = useState<TestCase[]>([]);
  const [sharedRuns, setSharedRuns] = useState<(BenchmarkRun | LongcutBenchmarkRunHttp)[]>([]);
  const [testsLoading, setTestsLoading] = useState(true);
  const [runsLoading, setRunsLoading] = useState(true);
  const [hoursToFetch, setHoursToFetch] = useState(12);
  const [includeLongcut, setIncludeLongcut] = useState(false);
  const [useLegacyLoading, setUseLegacyLoading] = useState(false);

  // Check if user is @altera.al
  const session = useSession();
  const canEdit = session.data?.user?.email?.endsWith('@altera.al') || false;

  // Fetch shared data on mount
  useEffect(() => {
    fetchSharedTests();
    fetchSharedRuns();
  }, []);

  const fetchSharedTests = async () => {
    try {
      setTestsLoading(true);
      const response = await fetch(`${MODAL_API_BASE_URL}/tests`, { cache: 'no-store' });
      const tests = await response.json();
      setSharedTests(tests);
    } catch (error) {
      console.error('Error loading test cases:', error);
    } finally {
      setTestsLoading(false);
    }
  };

  // Update fetchSharedRuns to use the includeLongcut parameter and useLegacyLoading
  const fetchSharedRuns = async () => {
    try {
      setRunsLoading(true);

      // Choose endpoint based on useLegacyLoading
      const endpoint = useLegacyLoading ? '/runs' : '/runs-light';
      const url = useLegacyLoading
        ? `${MODAL_API_BASE_URL}${endpoint}?hours=${hoursToFetch}&include_longcut=${includeLongcut}`
        : `${MODAL_API_BASE_URL}${endpoint}?hours=${hoursToFetch}`;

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
    } finally {
      setRunsLoading(false);
    }
  };

  // Add effect to refetch when hours, includeLongcut, or useLegacyLoading changes
  useEffect(() => {
    fetchSharedRuns();
  }, [hoursToFetch, includeLongcut, useLegacyLoading]);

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

  // Show login screen if not authenticated
  if (!session.data?.user) {
    return (
      <div className="h-screen flex items-center justify-center bg-gray-50">
        <div className="bg-white p-8 rounded-lg shadow-lg max-w-md w-full">
          <h1 className="text-2xl font-bold text-gray-900 mb-2">Benchmark Dashboard</h1>
          <p className="text-gray-600 mb-6">Sign in to continue</p>
          <button
            onClick={() => signIn.social({ provider: 'google', callbackURL: '/' })}
            className="w-full bg-excelgreen hover:bg-excelgreen/80 text-white font-medium py-3 px-4 rounded-lg transition-colors flex items-center justify-center gap-2 cursor-pointer"
          >
            Sign in with Google
          </button>
          <p className="text-xs text-gray-500 mt-4 text-center">
            Only @altera.al email addresses can create and run benchmarks
          </p>
        </div>
      </div>
    );
  }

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
            {session.data?.user?.email && (
              <span className="text-sm text-gray-600">
                {session.data.user.email}
                {canEdit && (
                  <span className="ml-2 px-2 py-0.5 bg-green-100 text-green-700 rounded text-xs">
                    Can Edit
                  </span>
                )}
              </span>
            )}
            <button
              onClick={() => signOut()}
              className="text-sm text-gray-600 hover:text-gray-900 underline"
            >
              Sign out
            </button>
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
                onTestsUpdate={fetchSharedTests}
                onRunsUpdate={fetchSharedRuns}
                onFetchSpecificRun={fetchSpecificRun}
                canEdit={canEdit}
                hoursToFetch={hoursToFetch}
                onHoursChange={setHoursToFetch}
                includeLongcut={includeLongcut}
                onIncludeLongcutChange={setIncludeLongcut}
                useLegacyLoading={useLegacyLoading}
                onUseLegacyLoadingChange={setUseLegacyLoading}
                userEmail={session.data?.user?.email || ''}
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
