/**
 * Custom hook for managing URL/search state in Benchmark Dashboard
 * Handles search parameters, view mode, and URL routing
 */

import { usePathname, useRouter, useSearchParams } from 'next/navigation';

export const useBenchmarkRouting = () => {
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();

  // Get view mode from URL params (default to tree view)
  const viewMode = searchParams.get('view') || 'tree';

  // Get search filter from URL params
  const searchFilter = searchParams.get('search') || '';

  /**
   * Update the search parameter in the URL
   */
  const updateSearchFilter = (value: string) => {
    const params = new URLSearchParams(searchParams.toString());
    if (value) {
      params.set('search', value);
    } else {
      params.delete('search');
    }
    router.push(`${pathname}?${params.toString()}`);
  };

  /**
   * Switch to a different view mode
   */
  const switchViewMode = (mode: 'list' | 'tree') => {
    const params = new URLSearchParams(searchParams.toString());
    if (mode === 'list') {
      params.set('view', 'list');
    } else {
      params.delete('view');
    }
    router.push(`${pathname}?${params.toString()}`);
  };

  return {
    viewMode,
    searchFilter,
    updateSearchFilter,
    switchViewMode,
    searchParams,
    router,
    pathname
  };
};
