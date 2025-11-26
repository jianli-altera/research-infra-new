'use client';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Slider } from '@/components/ui/slider';
import { Textarea } from '@/components/ui/textarea';
import { getAuthenticatedUrl } from '@/lib/api-client';
import { FileSpreadsheet } from 'lucide-react'; // Added import for FileSpreadsheet icon
import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { TestCase } from './benchmark-types'; // Add this import
import { MODAL_API_BASE_URL } from './benchmark-types';

interface SimpleGradingFormProps {
  taskId: string;
  onSubmit: (data: any) => void;
  onCancel: () => void;
  existingGrading?: any; // Add this prop
  outputFileUrl?: string; // Add these
  testCase?: TestCase; // This has everything we need including reference_file
}

const ACCURACY_FIELDS = [
  {
    key: 'accuracy_completeness_score',
    label: 'Completeness',
    description: 'Is the output complete?'
  },
  {
    key: 'accuracy_cell_contents_score',
    label: 'Accuracy',
    description: 'Are the cell contents correct (formulas and values)?'
  },
  {
    key: 'accuracy_cell_placement_score',
    label: 'Placement',
    description: 'Are the cells in the correct place compared to Golden?'
  }
];

const FORMAT_FIELDS = [
  {
    key: 'format_column_widths_score',
    label: 'Width',
    description: 'Are the column widths wide enough to read all text?'
  },
  {
    key: 'format_alignment_score',
    label: 'Alignment',
    description: 'Are the values consistently aligned in columns?'
  },
  {
    key: 'format_decimal_places_score',
    label: 'Decimal',
    description: 'Do the decimal places match the Golden?'
  },
  {
    key: 'format_colors_score',
    label: 'Colors',
    description: 'Do the colors match the Golden?'
  },
  {
    key: 'format_negative_numbers_score',
    label: 'Negatives',
    description: 'Are negative numbers formatted like Golden?'
  },
  {
    key: 'format_thousands_separator_score',
    label: 'Thousands',
    description: 'Do numbers greater than 1,000 include commas?'
  }
];

export function SimpleGradingForm({
  taskId,
  onSubmit,
  onCancel,
  existingGrading,
  outputFileUrl, // Added outputFileUrl prop
  testCase // Just this, no goldenFileUrl
}: SimpleGradingFormProps) {
  const [formData, setFormData] = useState<Record<string, any>>(() => {
    // Use existing grading data if provided
    if (existingGrading) {
      console.log('Existing grading:', existingGrading);
      return {
        tabs_graded: existingGrading.tabs_graded,
        accuracy_completeness_score: existingGrading.accuracy_completeness_score,
        accuracy_cell_contents_score: existingGrading.accuracy_cell_contents_score,
        accuracy_cell_placement_score: existingGrading.accuracy_cell_placement_score,
        accuracy_comments: existingGrading.accuracy_comments || '',
        format_column_widths_score: existingGrading.format_column_widths_score,
        format_alignment_score: existingGrading.format_alignment_score,
        format_decimal_places_score: existingGrading.format_decimal_places_score,
        format_colors_score: existingGrading.format_colors_score,
        format_negative_numbers_score: existingGrading.format_negative_numbers_score,
        format_thousands_separator_score: existingGrading.format_thousands_separator_score,
        format_comments: existingGrading.format_comments || ''
      };
    }

    console.log('No existing grading, using default values');
    // Default values for new grading
    return {
      tabs_graded: 0,
      accuracy_completeness_score: 0,
      accuracy_cell_contents_score: 0,
      accuracy_cell_placement_score: 0,
      accuracy_comments: '',
      format_column_widths_score: 0,
      format_alignment_score: 0,
      format_decimal_places_score: 0,
      format_colors_score: 0,
      format_negative_numbers_score: 0,
      format_thousands_separator_score: 0,
      format_comments: ''
    };
  });

  const updateField = (key: string, value: any) => {
    setFormData((prev) => ({ ...prev, [key]: value }));
  };

  const handleSubmit = () => {
    // Check if tabs_graded is set
    if (!formData.tabs_graded || formData.tabs_graded === 0) {
      alert('Please specify how many tabs you graded');
      return;
    }

    // Check all scores are set (not 0)
    const accuracyScores = ACCURACY_FIELDS.every((f) => formData[f.key] > 0);
    const formatScores = FORMAT_FIELDS.every((f) => formData[f.key] > 0);

    if (!accuracyScores || !formatScores) {
      alert('Please set all scoring fields before submitting');
      return;
    }

    onSubmit(formData);
  };

  // Helper function to handle number input with validation
  const handleNumberInput = (key: string, value: string, min: number, max: number) => {
    const num = parseInt(value);
    if (isNaN(num) || value === '') {
      updateField(key, 0);
    } else if (num < min) {
      updateField(key, min);
    } else if (num > max) {
      updateField(key, max);
    } else {
      updateField(key, num);
    }
  };

  return (
    <div className="mt-4 rounded border border-blue-200 bg-blue-50 p-4">
      <h4 className="mb-4 text-lg font-bold">Grade Task: {taskId}</h4>

      {/* Test Context */}
      {testCase && (
        <div className="mb-4 space-y-2 rounded border border-gray-200 bg-gray-50 p-3 text-sm">
          <div>
            <span className="font-medium">Query:</span> {testCase.user_query}
          </div>
          {testCase.golden_diff && (
            <div>
              <span className="font-medium text-blue-600">Expected Changes:</span>
              <div className="mt-1 rounded border border-gray-200 bg-white p-3">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  className="prose prose-sm prose-headings:text-blue-900 prose-headings:font-bold prose-h1:text-lg prose-h2:text-base prose-h3:text-sm prose-strong:text-gray-900 max-w-none [&>*:first-child]:mt-0 [&>*:last-child]:mb-0"
                >
                  {testCase.golden_diff}
                </ReactMarkdown>
              </div>
            </div>
          )}
          {/* Remove the initial file from here */}
        </div>
      )}

      {/* Download buttons */}
      <div className="mb-4 flex gap-2">
        {testCase?.initial_file && (
          <Button variant="outline" size="sm" asChild>
            <a
              href={getAuthenticatedUrl(
                `${MODAL_API_BASE_URL}/files/${testCase.initial_file.replace(/^\//, '')}`
              )}
              target="_blank"
              rel="noopener noreferrer"
              download
            >
              <FileSpreadsheet className="mr-2 h-4 w-4" />
              Download Initial File
            </a>
          </Button>
        )}
        {outputFileUrl && (
          <Button variant="outline" size="sm" asChild>
            <a
              href={getAuthenticatedUrl(outputFileUrl)}
              target="_blank"
              rel="noopener noreferrer"
              download
            >
              <FileSpreadsheet className="mr-2 h-4 w-4" />
              Download Agent Output
            </a>
          </Button>
        )}
        {testCase?.reference_file && (
          <Button variant="outline" size="sm" asChild>
            <a
              href={getAuthenticatedUrl(
                `${MODAL_API_BASE_URL}/files/${testCase.reference_file.replace(/^\//, '')}`
              )}
              target="_blank"
              rel="noopener noreferrer"
              download
            >
              <FileSpreadsheet className="mr-2 h-4 w-4" />
              Download Golden
            </a>
          </Button>
        )}
      </div>

      <div className="space-y-4">
        {/* Tabs count */}
        <div className="flex flex-col gap-1">
          <Label className="font-medium">Tabs</Label>
          <p className="mb-1 text-xs text-gray-600">Number of tabs requires grading</p>
          <Input
            type="number"
            min="1"
            value={formData.tabs_graded || ''}
            onChange={(e) => handleNumberInput('tabs_graded', e.target.value, 1, 20)}
            placeholder="Required"
            className={`w-24 ${!formData.tabs_graded || formData.tabs_graded === 0 ? 'border-red-500' : ''}`}
          />
        </div>

        {/* Accuracy Section */}
        <div className="border-t pt-4">
          <h5 className="mb-3 font-semibold">Accuracy (1-10)</h5>
          {ACCURACY_FIELDS.map((field) => (
            <div key={field.key} className="mb-3">
              <Label className="mb-0.5 block text-sm font-medium">{field.label}</Label>
              <p className="mb-2 text-xs text-gray-600">{field.description}</p>
              <div className="flex items-center gap-2">
                <Slider
                  value={[formData[field.key]]}
                  onValueChange={([value]) => updateField(field.key, value)}
                  min={0}
                  max={10}
                  step={1}
                  className="flex-1 py-3"
                />
                <Input
                  type="number"
                  min="0"
                  max="10"
                  value={formData[field.key] || ''}
                  onChange={(e) => handleNumberInput(field.key, e.target.value, 0, 10)}
                  className={`w-16 text-center ${formData[field.key] === 0 ? 'border-red-500' : ''}`}
                />
              </div>
            </div>
          ))}
          <Textarea
            placeholder="Explain accuracy scoring (optional)"
            value={formData.accuracy_comments}
            onChange={(e) => updateField('accuracy_comments', e.target.value)}
            rows={2}
            className="mt-2"
          />
        </div>

        {/* Format Section */}
        <div className="border-t pt-4">
          <h5 className="mb-3 font-semibold">Formatting (1-3)</h5>
          {FORMAT_FIELDS.map((field) => (
            <div key={field.key} className="mb-3">
              <Label className="mb-0.5 block text-sm font-medium">{field.label}</Label>
              <p className="mb-2 text-xs text-gray-600">{field.description}</p>
              <div className="flex items-center gap-2">
                <Slider
                  value={[formData[field.key]]}
                  onValueChange={([value]) => updateField(field.key, value)}
                  min={0}
                  max={3}
                  step={1}
                  className="flex-1 py-3"
                />
                <Input
                  type="number"
                  min="0"
                  max="3"
                  value={formData[field.key] || ''}
                  onChange={(e) => handleNumberInput(field.key, e.target.value, 0, 3)}
                  className={`w-16 text-center ${formData[field.key] === 0 ? 'border-red-500' : ''}`}
                />
              </div>
            </div>
          ))}
          <Textarea
            placeholder="Explain format scoring (optional)"
            value={formData.format_comments}
            onChange={(e) => updateField('format_comments', e.target.value)}
            rows={2}
            className="mt-2"
          />
        </div>

        {/* Actions */}
        <div className="flex gap-2 border-t pt-4">
          <Button onClick={handleSubmit} className="flex-1">
            {existingGrading ? 'Update Grade' : 'Submit Grade'}
          </Button>
          <Button variant="outline" onClick={onCancel} className="flex-1">
            Cancel
          </Button>
        </div>
      </div>
    </div>
  );
}
