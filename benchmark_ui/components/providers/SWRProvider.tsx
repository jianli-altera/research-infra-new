'use client';

import { authenticatedFetch } from '@/lib/api-client';
import { ReactNode } from 'react';
import { SWRConfig } from 'swr';

const fetcher = (url: string) => {
  return authenticatedFetch(url).then((res) => {
    if (!res.ok) throw new Error('API Error');
    return res.json();
  });
};

export function SWRProvider({ children }: { children: ReactNode }) {
  return (
    <SWRConfig
      value={{
        fetcher,
        revalidateOnFocus: false, // Don't refetch when window regains focus
        revalidateOnReconnect: true, // Refetch when network reconnects
        dedupingInterval: 2000, // Dedupe identical requests within 2s
        errorRetryCount: 2, // Retry failed requests twice
        shouldRetryOnError: true,
        // Development: shows which components are using SWR
        use:
          process.env.NODE_ENV === 'development'
            ? [
                (useSWRNext) => (key, fetcher, config) => {
                  console.log('[SWR] Key:', key);
                  return useSWRNext(key, fetcher, config);
                }
              ]
            : []
      }}
    >
      {children}
    </SWRConfig>
  );
}
