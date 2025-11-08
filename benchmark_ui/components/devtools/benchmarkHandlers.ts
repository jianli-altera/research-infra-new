/**
 * API handlers for benchmark operations
 * Extracted from BenchmarkDashboard to improve maintainability
 */

import { mutate } from 'swr';

interface StartBenchmarkRunParams {
  tests: Record<string, number>;
  targetUrl: string;
  prLink: string;
  model: string;
  triggerAnalysis?: boolean;
}

interface LongcutTestParams {
  tasks: Record<string, number>;
  taskType: 'name' | 'tag';
  agentUrl: string;
  triggerAnalysis?: boolean;
}

interface HandlerConfig {
  apiUrl: string;
  userEmail: string;
  setLoading: (loading: boolean) => void;
  loadBenchmarkRuns: () => Promise<void>;
  setShowNewRunDialog: (show: boolean) => void;
}

/**
 * Start a benchmark run using the v1 API
 */
export async function handleStartBenchmarkRun(
  params: StartBenchmarkRunParams,
  config: HandlerConfig
): Promise<any> {
  const { tests, targetUrl, prLink, model, triggerAnalysis } = params;
  const { apiUrl, userEmail, setLoading, loadBenchmarkRuns, setShowNewRunDialog } = config;

  try {
    setLoading(true);

    // Convert tests to task_runs format for v1 API
    const taskRuns: Record<string, any> = {};
    Object.entries(tests).forEach(([taskId, repeatCount]) => {
      taskRuns[taskId] = {
        task_id: taskId,
        task_repeat_count: repeatCount,
        verifier_repeat_counts_per_task_repeat: {}
      };
    });

    // Build request body for v1 API using task_runs structure
    const requestBody = {
      task_runs: taskRuns,
      agent_server_url: targetUrl, // Same as api_url for normal benchmarks
      api_url: targetUrl,
      model: model,
      description: prLink ? `PR: ${prLink}` : undefined,
      trigger_analysis: triggerAnalysis ?? false
    };

    // Prepare headers with authorization if available
    const headers: Record<string, string> = {
      'Content-Type': 'application/json'
    };

    // Add authorization header if user is authenticated
    if (userEmail) {
      headers['Authorization'] = `Bearer ${userEmail.split('@')[0]}`;
    }

    const response = await fetch(`${apiUrl}/v1/benchmark-runs`, {
      method: 'POST',
      headers,
      body: JSON.stringify(requestBody)
    });

    if (response.ok) {
      const result = await response.json();
      // Add small delay before refreshing to allow database to commit
      await new Promise((resolve) => setTimeout(resolve, 500));
      // Refresh runs after starting
      loadBenchmarkRuns();
      // Also invalidate SWR cache for tree view
      mutate((key) => typeof key === 'string' && key.includes('/v1/benchmark-runs'));
      setShowNewRunDialog(false);
      return result;
    } else {
      const error = await response.text();
      throw new Error(error || 'Failed to start benchmark run');
    }
  } catch (error) {
    console.error('Error starting benchmark run:', error);
    throw error;
  } finally {
    setLoading(false);
  }
}

/**
 * Start a longcut test using the v1 API
 */
export async function handleLongcutTest(
  params: LongcutTestParams,
  config: HandlerConfig
): Promise<any> {
  const { tasks, taskType, agentUrl, triggerAnalysis } = params;
  const { apiUrl, userEmail, setLoading, loadBenchmarkRuns, setShowNewRunDialog } = config;

  try {
    setLoading(true);

    let requestBody: any;

    if (taskType === 'tag') {
      // For tag-based discovery, use tags array format
      // tasks is a map of "tag1,tag2": repeatCount
      // We need to convert this to the v1 format
      const tagsArray: string[] = [];
      const repeatCounts = new Set<number>();

      Object.entries(tasks).forEach(([tagKey, count]) => {
        // Split comma-separated tags
        const tags = tagKey.split(',').map((t) => t.trim());
        tagsArray.push(...tags);
        repeatCounts.add(count);
      });

      // Validate that all repeat counts are the same (v1 API only supports one repeat count per request)
      if (repeatCounts.size > 1) {
        throw new Error(
          `Tag-based discovery only supports a single repeat count. Found multiple: ${Array.from(repeatCounts).join(', ')}`
        );
      }

      const repeatCount = repeatCounts.values().next().value || 1;

      requestBody = {
        tags: [...new Set(tagsArray)], // Remove duplicates
        require_all_tags: false, // Match ANY tag (OR condition)
        task_repeat_count: repeatCount,
        verifier_repeat_counts_per_task_repeat: {},
        agent_server_url: agentUrl, // Same as api_url for normal benchmarks
        api_url: agentUrl,
        model: 'claude-sonnet-4-5-20250929',
        trigger_analysis: triggerAnalysis ?? false
      };
    } else {
      // For explicit task IDs, use task_runs format
      const taskRuns: Record<string, any> = {};
      Object.entries(tasks).forEach(([taskId, repeatCount]) => {
        taskRuns[taskId] = {
          task_id: taskId,
          task_repeat_count: repeatCount,
          verifier_repeat_counts_per_task_repeat: {}
        };
      });

      requestBody = {
        task_runs: taskRuns,
        agent_server_url: agentUrl, // Same as api_url for normal benchmarks
        api_url: agentUrl,
        model: 'claude-sonnet-4-5-20250929',
        trigger_analysis: triggerAnalysis ?? false
      };
    }

    // Prepare headers with authorization if available
    const headers: Record<string, string> = {
      'Content-Type': 'application/json'
    };

    // Add authorization header if user is authenticated
    if (userEmail) {
      headers['Authorization'] = `Bearer ${userEmail.split('@')[0]}`;
    }

    const response = await fetch(`${apiUrl}/v1/benchmark-runs`, {
      method: 'POST',
      headers,
      body: JSON.stringify(requestBody)
    });

    if (response.ok) {
      const result = await response.json();
      // Add small delay before refreshing to allow database to commit
      await new Promise((resolve) => setTimeout(resolve, 500));
      // Refresh runs after starting
      loadBenchmarkRuns();
      // Also invalidate SWR cache for tree view
      mutate((key) => typeof key === 'string' && key.includes('/v1/benchmark-runs'));
      setShowNewRunDialog(false);
      return result;
    } else {
      const error = await response.text();
      throw new Error(error || 'Failed to start benchmark run');
    }
  } catch (error) {
    console.error('Error starting benchmark run:', error);
    throw error;
  } finally {
    setLoading(false);
  }
}

/**
 * Create a new test case
 */
export async function handleCreateTest(
  formData: FormData,
  config: HandlerConfig & {
    loadTests: () => Promise<void>;
    setShowCreateDialog: (show: boolean) => void;
  },
  showSuccessDialog = true
): Promise<any> {
  const { apiUrl, setLoading, loadTests, setShowCreateDialog } = config;

  setLoading(true);
  try {
    const response = await fetch(`${apiUrl}/tests`, {
      method: 'POST',
      body: formData
    });

    if (!response.ok) {
      throw new Error(`Failed to create test: ${response.statusText}`);
    }

    const result = await response.json();
    await loadTests();
    setShowCreateDialog(false);

    if (showSuccessDialog) {
      alert(`Test created successfully with ID: ${result.task_id}`);
    }

    return result;
  } catch (error) {
    console.error('Error creating test:', error);
    throw error;
  } finally {
    setLoading(false);
  }
}

/**
 * Update an existing test case
 */
export async function handleUpdateTest(
  taskId: string,
  formData: FormData,
  config: HandlerConfig & { loadTests: () => Promise<void>; setEditingTest: (test: any) => void }
): Promise<any> {
  const { apiUrl, setLoading, loadTests, setEditingTest } = config;

  setLoading(true);
  try {
    const response = await fetch(`${apiUrl}/tests/${taskId}`, {
      method: 'PUT',
      body: formData
    });

    if (!response.ok) {
      throw new Error(`Failed to update test: ${response.statusText}`);
    }

    await loadTests();
    setEditingTest(null);
  } catch (error) {
    console.error('Error updating test:', error);
    throw error;
  } finally {
    setLoading(false);
  }
}

/**
 * Re-verify a benchmark run
 */
export async function handleReverifyRun(
  runId: string,
  config: HandlerConfig & { loadBenchmarkRuns: () => Promise<void> }
): Promise<any> {
  const { apiUrl, userEmail, setLoading, loadBenchmarkRuns } = config;

  try {
    setLoading(true);

    const headers: Record<string, string> = {
      'Content-Type': 'application/json'
    };

    if (userEmail) {
      headers['Authorization'] = `Bearer ${userEmail.split('@')[0]}`;
    }

    const response = await fetch(`${apiUrl}/reverify/${runId}`, {
      method: 'POST',
      headers
    });

    if (response.ok) {
      await loadBenchmarkRuns();
      alert('Reverification started successfully');
    } else {
      const error = await response.text();
      throw new Error(error || 'Failed to start reverification');
    }
  } catch (error) {
    console.error('Error starting reverification:', error);
    alert(`Error: ${error}`);
  } finally {
    setLoading(false);
  }
}

/**
 * Analyze a benchmark run with Kraken
 */
export async function handleAnalyzeBenchmark(runId: string, config: HandlerConfig): Promise<any> {
  const { apiUrl, setLoading } = config;

  try {
    setLoading(true);

    const response = await fetch(`${apiUrl}/analyze/${runId}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      }
    });

    if (response.ok) {
      const result = await response.json();
      alert('Analysis started successfully');
      return result;
    } else {
      const error = await response.text();
      throw new Error(error || 'Failed to start analysis');
    }
  } catch (error) {
    console.error('Error starting analysis:', error);
    alert(`Error: ${error}`);
  } finally {
    setLoading(false);
  }
}
