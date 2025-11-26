#!/usr/bin/env python3
"""
Interactive JSONL Conversation/Fine-tuning Data Viewer

Launch a web interface to browse and inspect JSONL data files.
Supports both conversation format (from extract_*_conversations.py)
and fine-tuning format (from convert_to_finetuning_data.py).

Usage:
    ./viewer.py <jsonl_file> [--port 8000] [--host localhost]
"""

import argparse
import html
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse


class JSONLViewer:
    """Handles loading and serving JSONL data."""

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.examples = []
        self.format_type = "unknown"
        self.load_data()

    def load_data(self):
        """Load JSONL file into memory."""
        print(f"Loading {self.filepath}...")
        with open(self.filepath, "r") as f:
            for i, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    example = json.loads(line)
                    self.examples.append(example)
                except json.JSONDecodeError as e:
                    print(f"Warning: Line {i} invalid JSON: {e}")

        # Detect format from first example
        if self.examples:
            self.format_type = self.detect_format(self.examples[0])

        print(f"Loaded {len(self.examples)} examples (format: {self.format_type})")

    def detect_format(self, example: Dict[str, Any]) -> str:
        """Detect if this is conversation format or fine-tuning format."""
        if "turns" in example and "metadata" in example:
            return "conversation"
        elif "messages" in example:
            return "finetuning"
        return "unknown"

    def get_example(self, index: int) -> Dict[str, Any]:
        """Get example by index."""
        if 0 <= index < len(self.examples):
            return self.examples[index]
        return {}

    def get_stats(self) -> Dict[str, Any]:
        """Get dataset statistics."""
        if not self.examples:
            return {}

        stats = {
            "format": self.format_type,
            "total": len(self.examples),
            "with_system": 0,
            "with_tools": 0,
            "avg_messages": 0,
            "tools_used": set(),
        }

        # Add conversation-specific stats
        if self.format_type == "conversation":
            stats["avg_turns"] = 0
            stats["total_llm_calls"] = 0
            stats["total_tokens"] = 0
            stats["total_cost"] = 0
            total_turns = 0

        total_messages = 0

        for ex in self.examples:
            if self.format_type == "conversation":
                # Conversation format: turns with type field
                messages = ex.get("turns", [])
                total_messages += len(messages)

                # Conversation stats
                total_turns += ex.get("num_turns", 0)
                metadata = ex.get("metadata", {})
                stats["total_llm_calls"] += metadata.get("num_llm_calls", 0)
                stats["total_tokens"] += metadata.get("total_tokens", 0) or 0
                stats["total_cost"] += metadata.get("total_cost", 0) or 0

                # Check for system message
                if any(m.get("type") == "system" for m in messages):
                    stats["with_system"] += 1

                # Check for tool usage
                if any(m.get("type") == "tool" for m in messages):
                    stats["with_tools"] += 1

            else:
                # Fine-tuning format: messages with role field
                messages = ex.get("messages", [])
                total_messages += len(messages)

                # Check for system prompt
                if any(m.get("role") == "system" for m in messages):
                    stats["with_system"] += 1

                # Check for tool usage
                has_tools = False
                for msg in messages:
                    if msg.get("role") == "assistant":
                        content = msg.get("content", "")
                        if isinstance(content, list):
                            for part in content:
                                if (
                                    isinstance(part, dict)
                                    and part.get("type") == "tool_use"
                                ):
                                    has_tools = True
                                    stats["tools_used"].add(part.get("name", "unknown"))

                if has_tools:
                    stats["with_tools"] += 1

        stats["avg_messages"] = (
            total_messages / len(self.examples) if self.examples else 0
        )
        stats["tools_used"] = sorted(list(stats["tools_used"]))

        if self.format_type == "conversation":
            stats["avg_turns"] = (
                total_turns / len(self.examples) if self.examples else 0
            )

        return stats


class ViewerRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the viewer."""

    viewer: JSONLViewer = None

    def log_message(self, format, *args):
        """Suppress default logging."""
        pass

    def do_GET(self):
        """Handle GET requests."""
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/":
            self.serve_index()
        elif path == "/api/stats":
            self.serve_stats()
        elif path == "/api/example":
            index = int(params.get("index", ["0"])[0])
            self.serve_example(index)
        elif path == "/style.css":
            self.serve_css()
        elif path == "/script.js":
            self.serve_js()
        else:
            self.send_error(404)

    def serve_index(self):
        """Serve the main HTML page."""
        html_content = """
<!DOCTYPE html>
<html>
<head>
    <title>JSONL Data Viewer</title>
    <link rel="stylesheet" href="/style.css">
</head>
<body>
    <div class="container">
        <header>
            <h1>JSONL Data Viewer</h1>
            <div id="stats" class="stats"></div>
        </header>

        <div class="navigation">
            <button id="prev" onclick="navigate(-1)">← Previous</button>
            <span id="position">Example <span id="current">1</span> of <span id="total">0</span></span>
            <button id="next" onclick="navigate(1)">Next →</button>
            <input type="number" id="goto" placeholder="Go to #" min="1" style="width: 100px; margin-left: 20px;">
            <button onclick="goToExample()">Go</button>
        </div>

        <div id="example-container"></div>
    </div>

    <script src="/script.js"></script>
</body>
</html>
"""
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        self.wfile.write(html_content.encode())

    def serve_css(self):
        """Serve CSS styles."""
        css_content = """
* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
    background: #f5f5f5;
    color: #333;
    line-height: 1.6;
}

.container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 20px;
}

header {
    background: white;
    padding: 20px;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    margin-bottom: 20px;
}

h1 {
    color: #2c3e50;
    margin-bottom: 15px;
}

.stats {
    display: flex;
    gap: 20px;
    flex-wrap: wrap;
}

.stat-item {
    background: #ecf0f1;
    padding: 10px 15px;
    border-radius: 4px;
    font-size: 14px;
}

.stat-label {
    font-weight: 600;
    color: #7f8c8d;
    font-size: 12px;
    text-transform: uppercase;
}

.stat-value {
    font-size: 18px;
    color: #2c3e50;
    font-weight: bold;
}

.navigation {
    background: white;
    padding: 15px;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    margin-bottom: 20px;
    display: flex;
    align-items: center;
    gap: 10px;
}

button {
    background: #3498db;
    color: white;
    border: none;
    padding: 10px 20px;
    border-radius: 4px;
    cursor: pointer;
    font-size: 14px;
    font-weight: 500;
}

button:hover {
    background: #2980b9;
}

button:disabled {
    background: #bdc3c7;
    cursor: not-allowed;
}

#position {
    font-size: 16px;
    margin: 0 10px;
}

#example-container {
    background: white;
    padding: 20px;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.message {
    margin-bottom: 20px;
    padding: 15px;
    border-radius: 6px;
    border-left: 4px solid #ccc;
}

.message.system {
    background: #fff9e6;
    border-left-color: #f39c12;
}

.message.user {
    background: #e8f4f8;
    border-left-color: #3498db;
}

.message.assistant {
    background: #e8f8e8;
    border-left-color: #27ae60;
}

.message-header {
    display: flex;
    align-items: center;
    margin-bottom: 10px;
}

.role-badge {
    display: inline-block;
    padding: 4px 10px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    margin-right: 10px;
}

.role-badge.system { background: #f39c12; color: white; }
.role-badge.user { background: #3498db; color: white; }
.role-badge.assistant { background: #27ae60; color: white; }

.message-content {
    margin-left: 10px;
}

.content-text {
    white-space: pre-wrap;
    font-size: 14px;
    line-height: 1.8;
}

.tool-call {
    background: #fff;
    border: 1px solid #e0e0e0;
    border-radius: 4px;
    padding: 12px;
    margin: 10px 0;
}

.tool-header {
    display: flex;
    align-items: center;
    margin-bottom: 8px;
}

.tool-icon {
    background: #9b59b6;
    color: white;
    padding: 4px 8px;
    border-radius: 3px;
    font-size: 11px;
    font-weight: 600;
    margin-right: 8px;
}

.tool-name {
    font-weight: 600;
    color: #9b59b6;
}

.tool-id {
    font-size: 12px;
    color: #95a5a6;
    margin-left: 10px;
}

.tool-input {
    background: #f8f9fa;
    border-radius: 3px;
    padding: 10px;
    font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
    font-size: 13px;
    overflow-x: auto;
}

.tool-result {
    background: #f0f0f0;
    border: 1px solid #d0d0d0;
    border-radius: 4px;
    padding: 12px;
    margin: 10px 0;
}

.tool-result-header {
    font-weight: 600;
    color: #7f8c8d;
    margin-bottom: 8px;
    font-size: 12px;
    text-transform: uppercase;
}

.json-view {
    background: #f8f9fa;
    border-radius: 4px;
    padding: 15px;
    font-family: 'Monaco', 'Menlo', 'Ubuntu Mono', monospace;
    font-size: 12px;
    overflow-x: auto;
    max-height: 400px;
    overflow-y: auto;
}

pre {
    margin: 0;
    white-space: pre-wrap;
    word-wrap: break-word;
}

.error {
    background: #ffe6e6;
    border: 1px solid #ff4444;
    border-radius: 4px;
    padding: 15px;
    color: #cc0000;
}

.tools-list {
    margin-top: 10px;
    font-size: 13px;
}

.tool-tag {
    display: inline-block;
    background: #9b59b6;
    color: white;
    padding: 3px 8px;
    border-radius: 3px;
    margin: 2px;
    font-size: 11px;
}
"""
        self.send_response(200)
        self.send_header("Content-type", "text/css")
        self.end_headers()
        self.wfile.write(css_content.encode())

    def serve_js(self):
        """Serve JavaScript code."""
        js_content = """
let currentIndex = 0;
let totalExamples = 0;

async function loadStats() {
    const response = await fetch('/api/stats');
    const stats = await response.json();

    totalExamples = stats.total;
    document.getElementById('total').textContent = totalExamples;

    const statsHtml = `
        <div class="stat-item">
            <div class="stat-label">Total Examples</div>
            <div class="stat-value">${stats.total}</div>
        </div>
        <div class="stat-item">
            <div class="stat-label">With System Prompts</div>
            <div class="stat-value">${stats.with_system} (${Math.round(stats.with_system/stats.total*100)}%)</div>
        </div>
        <div class="stat-item">
            <div class="stat-label">With Tool Calls</div>
            <div class="stat-value">${stats.with_tools} (${Math.round(stats.with_tools/stats.total*100)}%)</div>
        </div>
        <div class="stat-item">
            <div class="stat-label">Avg Messages</div>
            <div class="stat-value">${stats.avg_messages.toFixed(1)}</div>
        </div>
        ${stats.tools_used && stats.tools_used.length > 0 ? `
        <div class="stat-item" style="flex-basis: 100%;">
            <div class="stat-label">Tools Used</div>
            <div class="tools-list">
                ${stats.tools_used.map(tool => `<span class="tool-tag">${escapeHtml(tool)}</span>`).join('')}
            </div>
        </div>
        ` : ''}
        ${stats.format === 'conversation' ? `
        <div class="stat-item">
            <div class="stat-label">Avg Turns</div>
            <div class="stat-value">${stats.avg_turns ? stats.avg_turns.toFixed(1) : '0'}</div>
        </div>
        <div class="stat-item">
            <div class="stat-label">Total LLM Calls</div>
            <div class="stat-value">${stats.total_llm_calls ? stats.total_llm_calls.toLocaleString() : '0'}</div>
        </div>
        <div class="stat-item">
            <div class="stat-label">Total Tokens</div>
            <div class="stat-value">${stats.total_tokens ? stats.total_tokens.toLocaleString() : '0'}</div>
        </div>
        ${stats.total_cost > 0 ? `
        <div class="stat-item">
            <div class="stat-label">Total Cost</div>
            <div class="stat-value">$${stats.total_cost.toFixed(2)}</div>
        </div>
        ` : ''}
        ` : ''}
    `;

    document.getElementById('stats').innerHTML = statsHtml;
}

async function loadExample(index) {
    const response = await fetch(`/api/example?index=${index}`);
    const example = await response.json();

    currentIndex = index;
    document.getElementById('current').textContent = index + 1;
    document.getElementById('goto').value = index + 1;

    // Update navigation buttons
    document.getElementById('prev').disabled = index === 0;
    document.getElementById('next').disabled = index >= totalExamples - 1;

    renderExample(example);
}

function renderExample(example) {
    const container = document.getElementById('example-container');

    // Detect format: conversation or fine-tuning
    const isConversation = example.turns && example.metadata;
    const messages = isConversation ? example.turns : example.messages;

    if (!messages) {
        container.innerHTML = '<div class="error">Invalid example format</div>';
        return;
    }

    let html = '';

    // Show metadata for conversation format
    if (isConversation) {
        const meta = example.metadata || {};
        html += `<div style="background: #f8f9fa; padding: 15px; border-radius: 6px; margin-bottom: 20px;">`;
        html += `<div style="font-weight: 600; margin-bottom: 8px; color: #2c3e50;">Conversation Metadata</div>`;
        html += `<div style="font-size: 13px; color: #7f8c8d;">`;
        html += `Trace ID: ${escapeHtml(meta.trace_id || 'N/A')}<br>`;
        html += `Turns: ${example.num_turns || 0} | Messages: ${example.num_messages || messages.length}<br>`;
        html += `LLM Calls: ${meta.num_llm_calls || 0} | Tokens: ${(meta.total_tokens || 0).toLocaleString()}`;
        if (meta.total_cost) {
            html += ` | Cost: $${meta.total_cost.toFixed(4)}`;
        }
        html += `</div></div>`;
    }

    for (const msg of messages) {
        // Support both 'type' (conversation) and 'role' (fine-tuning)
        const role = msg.type || msg.role || 'unknown';
        const content = msg.content;

        // Map conversation types to fine-tuning roles for consistent styling
        const roleMap = {
            'human': 'user',
            'ai': 'assistant',
            'tool': 'tool',
            'system': 'system'
        };
        const displayRole = roleMap[role] || role;

        html += `<div class="message ${displayRole}">`;
        html += `<div class="message-header">`;
        html += `<span class="role-badge ${displayRole}">${displayRole}</span>`;
        html += `</div>`;
        html += `<div class="message-content">`;

        if (typeof content === 'string') {
            html += `<div class="content-text">${escapeHtml(content)}</div>`;
        } else if (Array.isArray(content)) {
            for (const part of content) {
                if (part.type === 'text') {
                    html += `<div class="content-text">${escapeHtml(part.text)}</div>`;
                } else if (part.type === 'tool_use') {
                    html += renderToolUse(part);
                } else if (part.type === 'tool_result') {
                    html += renderToolResult(part);
                }
            }
        }

        // Also render tool_calls if present (LangSmith format - has properly parsed args)
        if (msg.tool_calls && Array.isArray(msg.tool_calls)) {
            for (const toolCall of msg.tool_calls) {
                html += renderToolCall(toolCall);
            }
        }

        html += `</div></div>`;
    }

    // Add raw JSON view
    html += `<details style="margin-top: 20px;">
        <summary style="cursor: pointer; font-weight: 600; color: #7f8c8d;">View Raw JSON</summary>
        <div class="json-view">
            <pre>${escapeHtml(JSON.stringify(example, null, 2))}</pre>
        </div>
    </details>`;

    container.innerHTML = html;
}

function renderToolUse(part) {
    // Try to get input from partial_json first (LangSmith format), then fall back to input
    let toolInput = part.input || {};
    if (part.partial_json) {
        try {
            toolInput = JSON.parse(part.partial_json);
        } catch (e) {
            // If parsing fails, use the string as-is
            toolInput = part.partial_json;
        }
    }

    return `
        <div class="tool-call">
            <div class="tool-header">
                <span class="tool-icon">TOOL</span>
                <span class="tool-name">${escapeHtml(part.name || 'unknown')}</span>
                ${part.id ? `<span class="tool-id">${escapeHtml(part.id)}</span>` : ''}
            </div>
            <div class="tool-input">
                <pre>${escapeHtml(typeof toolInput === 'string' ? toolInput : JSON.stringify(toolInput, null, 2))}</pre>
            </div>
        </div>
    `;
}

function renderToolCall(toolCall) {
    // Render tool_calls format (has properly parsed args)
    return `
        <div class="tool-call">
            <div class="tool-header">
                <span class="tool-icon">TOOL</span>
                <span class="tool-name">${escapeHtml(toolCall.name || 'unknown')}</span>
                ${toolCall.id ? `<span class="tool-id">${escapeHtml(toolCall.id)}</span>` : ''}
            </div>
            <div class="tool-input">
                <pre>${escapeHtml(JSON.stringify(toolCall.args || {}, null, 2))}</pre>
            </div>
        </div>
    `;
}

function renderToolResult(part) {
    return `
        <div class="tool-result">
            <div class="tool-result-header">Tool Result</div>
            ${part.tool_use_id ? `<div style="font-size: 12px; color: #95a5a6; margin-bottom: 8px;">ID: ${escapeHtml(part.tool_use_id)}</div>` : ''}
            <div class="content-text">${escapeHtml(typeof part.content === 'string' ? part.content : JSON.stringify(part.content, null, 2))}</div>
        </div>
    `;
}

function navigate(direction) {
    const newIndex = currentIndex + direction;
    if (newIndex >= 0 && newIndex < totalExamples) {
        loadExample(newIndex);
    }
}

function goToExample() {
    const input = document.getElementById('goto');
    const index = parseInt(input.value) - 1;
    if (index >= 0 && index < totalExamples) {
        loadExample(index);
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Keyboard navigation
document.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft') {
        navigate(-1);
    } else if (e.key === 'ArrowRight') {
        navigate(1);
    }
});

// Initialize
loadStats();
loadExample(0);
"""
        self.send_response(200)
        self.send_header("Content-type", "application/javascript")
        self.end_headers()
        self.wfile.write(js_content.encode())

    def serve_stats(self):
        """Serve dataset statistics as JSON."""
        stats = self.viewer.get_stats()
        self.send_response(200)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(stats).encode())

    def serve_example(self, index: int):
        """Serve a specific example as JSON."""
        example = self.viewer.get_example(index)
        self.send_response(200)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(example).encode())


def main():
    parser = argparse.ArgumentParser(
        description="Interactive JSONL Data Viewer (supports conversation and fine-tuning formats)"
    )
    parser.add_argument("jsonl_file", help="Path to JSONL file to visualize")
    parser.add_argument(
        "--port", type=int, default=8000, help="Port to serve on (default: 8000)"
    )
    parser.add_argument(
        "--host", default="localhost", help="Host to bind to (default: localhost)"
    )

    args = parser.parse_args()

    if not os.path.exists(args.jsonl_file):
        print(f"Error: File not found: {args.jsonl_file}")
        return 1

    # Load data
    viewer = JSONLViewer(args.jsonl_file)

    if not viewer.examples:
        print("Error: No examples found in file")
        return 1

    # Set up server
    ViewerRequestHandler.viewer = viewer

    server = HTTPServer((args.host, args.port), ViewerRequestHandler)

    print(f"\n{'=' * 60}")
    print(f"JSONL Viewer Started")
    print(f"{'=' * 60}")
    print(f"File:     {args.jsonl_file}")
    print(f"Examples: {len(viewer.examples)}")
    print(f"URL:      http://{args.host}:{args.port}")
    print(f"\nPress Ctrl+C to stop")
    print(f"{'=' * 60}\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\nShutting down...")
        server.shutdown()

    return 0


if __name__ == "__main__":
    exit(main())
