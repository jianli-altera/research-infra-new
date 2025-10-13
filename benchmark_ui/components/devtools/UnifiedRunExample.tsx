/**
 * Compact Unified Run Card - matches the style of the original RunCard
 * Shows the new agnostic schema in a familiar, compact format
 */

import React from 'react';
import { ExternalLink, ChevronDown, ChevronUp } from 'lucide-react';
import type { UnifiedRun, UnifiedGroup, UnifiedItem, UnifiedVerification } from './unified-types';
import { 
  getRunDisplayName, 
  getRunUrlDisplay, 
  getRunStatusDisplay, 
  getRunStatusColor,
  getAllItems,
  getAllVerifications
} from './unified-adapter';

interface UnifiedRunExampleProps {
  run: UnifiedRun;
}

export function UnifiedRunExample({ run }: UnifiedRunExampleProps) {
  const [isExpanded, setIsExpanded] = React.useState(false);
  const allItems = getAllItems(run);
  const allVerifications = getAllVerifications(run);

  return (
    <div className="border rounded-lg min-w-[800px]">
      <div className="p-4 relative">
        <div className="flex justify-between items-start">
          <div className="space-y-2">
            <div className="flex items-start justify-center space-x-3">
              <div className="flex flex-col items-start">
                <span className={`text-xs font-medium mb-1 ${
                  run.kind === 'shortcut' ? 'text-blue-600' : 'text-purple-600'
                }`}>
                  {run.kind === 'shortcut' ? 'Shortcut Run' : 'Longcut Run'} (Unified)
                </span>
                <span className="font-mono text-sm bg-gray-100 px-2 py-1 rounded">
                  {getRunDisplayName(run)}
                </span>
              </div>
              
              {/* URL Link */}
              <div className="flex items-center space-x-3 pt-5.5">
                {(run.target_url || run.api_url) && (
                  <a
                    href={run.target_url || run.api_url || '#'}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-sm text-gray-600 hover:text-gray-800 hover:underline flex items-center gap-1"
                  >
                    <ExternalLink className="w-3 h-3" />
                    {getRunUrlDisplay(run)}
                  </a>
                )}
              </div>
            </div>
            
            {/* Status Display */}
            <div className="text-sm text-gray-600">
              {getRunStatusDisplay(run)}
            </div>
          </div>

          {/* Expand/Collapse Button */}
          <button
            onClick={() => setIsExpanded(!isExpanded)}
            className="flex items-center gap-1 text-sm text-gray-600 hover:text-gray-800"
          >
            {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            {isExpanded ? 'Collapse' : 'Expand'}
          </button>
        </div>

        {/* Expanded Content */}
        {isExpanded && (
          <div className="mt-4 pt-4 border-t">
            <div className="text-sm text-gray-600 mb-3">
              <strong>Unified Structure:</strong> {run.groups.length} group(s) → {allItems.length} item(s) → {allVerifications.length} verification(s)
            </div>
            
            {run.groups.map((group) => (
              <UnifiedGroupCompact key={group.id} group={group} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

interface UnifiedGroupCompactProps {
  group: UnifiedGroup;
}

function UnifiedGroupCompact({ group }: UnifiedGroupCompactProps) {
  return (
    <div className="mb-3 p-2 bg-gray-50 rounded">
      <div className="flex justify-between items-center mb-2">
        <span className="font-medium text-sm">Group: {group.id}</span>
        <span className="text-xs text-gray-600">
          {group.total_items} items, {group.total_validations} verifications
        </span>
      </div>
      
      {/* Items Summary */}
      <div className="space-y-1">
        {group.items.slice(0, 5).map((item) => (
          <div key={item.id} className="flex justify-between items-center text-xs">
            <span className="font-mono">{item.id}</span>
            <span className={`px-1 py-0.5 rounded text-xs ${
              item.state === 'SUCCESS' ? 'bg-green-100 text-green-800' :
              item.state === 'FAILED' ? 'bg-red-100 text-red-800' :
              item.state === 'running' ? 'bg-orange-100 text-orange-800' :
              'bg-gray-100 text-gray-800'
            }`}>
              {item.state}
            </span>
          </div>
        ))}
        {group.items.length > 5 && (
          <div className="text-xs text-gray-500">
            ... and {group.items.length - 5} more items
          </div>
        )}
      </div>
    </div>
  );
}
