'use client';

import { env } from '@/lib/env';
import { Check, Copy, ExternalLink } from 'lucide-react';
import { useState } from 'react';

export default function DocsPage() {
  const apiUrl = env.NEXT_PUBLIC_MODAL_API_BASE_URL;
  const docsUrl = `${apiUrl}/docs`;
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(apiUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch (err) {
      console.error('Failed to copy:', err);
    }
  };

  return (
    <div className="flex h-full flex-col">
      {/* Header with API URL and actions */}
      <div className="border-b bg-white px-6 py-4">
        <div className="flex items-center justify-between gap-4">
          <div className="flex min-w-0 flex-1 items-center gap-3">
            <span className="text-sm font-medium text-gray-700">Active API URL:</span>
            <code className="min-w-0 flex-1 truncate font-mono text-sm text-gray-900">
              {apiUrl}
            </code>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={handleCopy}
              className="flex items-center gap-1 rounded-md bg-gray-200 px-3 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-300"
              title="Copy to clipboard"
            >
              {copied ? (
                <>
                  <Check className="h-4 w-4" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-4 w-4" />
                  Copy
                </>
              )}
            </button>
            <a
              href={docsUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="bg-excelgreen hover:bg-excelgreen/90 flex items-center gap-1 rounded-md px-3 py-1.5 text-sm font-medium text-white transition-colors"
            >
              Open in new tab
              <ExternalLink className="h-4 w-4" />
            </a>
          </div>
        </div>
      </div>

      {/* FastAPI Docs Iframe - full height */}
      <div className="flex-1">
        <iframe
          src={docsUrl}
          className="h-full w-full"
          title="FastAPI Documentation"
          sandbox="allow-same-origin allow-scripts allow-forms allow-popups"
        />
      </div>
    </div>
  );
}
