import { authenticatedFetch } from '@/lib/api-client';
import { useEffect, useState } from 'react';

export interface PullRequest {
  number: number | null;
  title: string;
  branch: string;
  author: string | null;
  updated_at: string | null;
  draft: boolean;
  url: string;
  is_default_branch: boolean;
}

interface PullRequestsResponse {
  repository: string;
  pull_requests: PullRequest[];
  count: number;
}

export function useRepositoryBranches(apiUrl: string, enabled: boolean) {
  const [pullRequests, setPullRequests] = useState<PullRequest[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled) {
      setPullRequests([]);
      setLoading(false);
      setError(null);
      return;
    }

    const fetchPullRequests = async () => {
      setLoading(true);
      setError(null);

      try {
        const response = await authenticatedFetch(`${apiUrl}/v1/repository/pull-requests`);

        if (!response.ok) {
          const errorData = await response.json();
          throw new Error(errorData.error || 'Failed to fetch pull requests');
        }

        const data: PullRequestsResponse = await response.json();
        setPullRequests(data.pull_requests);
      } catch (err) {
        const errorMessage = err instanceof Error ? err.message : 'Unknown error';
        setError(errorMessage);
        setPullRequests([]);
      } finally {
        setLoading(false);
      }
    };

    fetchPullRequests();
  }, [apiUrl, enabled]);

  return { pullRequests, loading, error };
}
