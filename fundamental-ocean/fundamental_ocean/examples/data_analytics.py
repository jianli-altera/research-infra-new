#!/usr/bin/env python3
"""
Analytics script for benchmark run traces.

This script extracts traces for a specific benchmark run and provides
comprehensive analytics on agent traces and message history.

uv run fundamental_ocean/examples/data_analytics.py --benchmark-run-id benchmark_20250905_063726_1e053adb
"""

import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Dict, List

from fundamental_ocean import Ocean
from fundamental_ocean.models import BenchmarkExecution
from rich.console import Console
from rich.table import Table


class BenchmarkAnalytics:
    """Analytics for benchmark run traces."""

    def __init__(self, benchmark_run_id: str):
        self.benchmark_run_id = benchmark_run_id
        self.console = Console()
        self.executions: List[BenchmarkExecution] = []

    def fetch_executions(self) -> None:
        """Fetch all executions for the benchmark run."""
        self.console.print(
            f"[blue]Fetching executions for benchmark run: {self.benchmark_run_id}[/blue]"
        )

        with Ocean() as ocean:
            # Get count first
            total_count = ocean.executions.count(benchmark_run_id=self.benchmark_run_id)
            self.console.print(f"[green]Total executions found: {total_count}[/green]")

            # Fetch all executions
            self.executions = ocean.executions.query(
                benchmark_run_id=self.benchmark_run_id
            )

    def analyze_message_history(self) -> Dict[str, Any]:
        """Analyze message history across all traces."""
        message_stats = {
            "total_messages": 0,
            "messages_per_trace": [],
            "message_types": Counter(),
            "message_lengths": [],
            "tool_calls": Counter(),
            "average_conversation_length": 0,
            "message_role_distribution": Counter(),
        }

        for execution in self.executions:
            if (
                not execution.agent_traces
                or not execution.agent_traces[0].message_history
            ):
                continue

            messages = execution.agent_traces[0].message_history
            num_messages = len(messages)

            message_stats["total_messages"] += num_messages
            message_stats["messages_per_trace"].append(num_messages)

            for msg in messages:
                # Messages are LangChain BaseMessage instances (validated by AgentTrace.message_history)
                # LangChain messages use 'type' field: 'system', 'human', 'ai', 'tool'
                # Map to traditional role names for analytics
                msg_type = msg.type
                role_map = {
                    "system": "system",
                    "human": "user",
                    "ai": "assistant",
                    "tool": "tool",
                }
                role = role_map.get(msg_type, msg_type)
                content = msg.content
                tool_calls = getattr(msg, "tool_calls", None)

                # Count message roles
                message_stats["message_role_distribution"][role] += 1

                # Analyze content length
                if isinstance(content, str):
                    message_stats["message_lengths"].append(len(content))
                elif isinstance(content, list):
                    # Handle structured content
                    total_length = sum(len(str(item)) for item in content)
                    message_stats["message_lengths"].append(total_length)

                # Check for tool calls
                # In LangChain AIMessage, tool_calls is a list of dicts with 'name', 'args', 'id' keys
                if tool_calls:
                    for tool_call in tool_calls:
                        # tool_call is a dict like: {'name': 'func', 'args': {...}, 'id': '...', 'type': 'tool_call'}
                        tool_name = (
                            tool_call.get("name", "unknown")
                            if isinstance(tool_call, dict)
                            else getattr(tool_call, "name", "unknown")
                        )
                        message_stats["tool_calls"][tool_name] += 1

        # Calculate averages
        if message_stats["messages_per_trace"]:
            message_stats["average_conversation_length"] = statistics.mean(
                message_stats["messages_per_trace"]
            )
            message_stats["min_conversation_length"] = min(
                message_stats["messages_per_trace"]
            )
            message_stats["max_conversation_length"] = max(
                message_stats["messages_per_trace"]
            )

        if message_stats["message_lengths"]:
            message_stats["average_message_length"] = statistics.mean(
                message_stats["message_lengths"]
            )
            message_stats["median_message_length"] = statistics.median(
                message_stats["message_lengths"]
            )

        return message_stats

    def analyze_agent_traces(self) -> Dict[str, Any]:
        """Analyze agent trace details."""
        agent_stats = {
            "total_traces": len(self.executions),
            "agents": Counter(),
            "models": Counter(),
            "execution_times": [],
            "tools_available": Counter(),
            "code_execution_environments": Counter(),
            "completion_status": Counter(),
            "error_types": Counter(),
        }

        for execution in self.executions:
            if not execution.agent_traces:
                continue

            trace = execution.agent_traces[0]

            # Count agents and models
            agent_stats["agents"][trace.agent_name] += 1
            agent_stats["models"][trace.model] += 1

            # Execution time
            if execution.duration_ms:
                agent_stats["execution_times"].append(execution.duration_ms)

            # Tools available
            if trace.tools:
                for tool in trace.tools:
                    tool_name = (
                        tool if isinstance(tool, str) else tool.get("name", "unknown")
                    )
                    agent_stats["tools_available"][tool_name] += 1

            # Code execution environment
            if execution.code_execution_environment:
                agent_stats["code_execution_environments"][
                    execution.code_execution_environment
                ] += 1

            # For now, consider all executions as successful since there's no error field
            agent_stats["completion_status"]["success"] += 1

        # Calculate execution time statistics
        if agent_stats["execution_times"]:
            agent_stats["avg_execution_time_ms"] = statistics.mean(
                agent_stats["execution_times"]
            )
            agent_stats["median_execution_time_ms"] = statistics.median(
                agent_stats["execution_times"]
            )
            agent_stats["min_execution_time_ms"] = min(agent_stats["execution_times"])
            agent_stats["max_execution_time_ms"] = max(agent_stats["execution_times"])

        return agent_stats

    def analyze_verification_results(self) -> Dict[str, Any]:
        """Analyze verification results."""
        verification_stats = {
            "total_verifications": 0,
            "verification_types": Counter(),
            "score_distribution": [],
            "scores_by_type": defaultdict(list),
            "pass_rate": 0,
            "average_score": 0,
        }

        for execution in self.executions:
            if (
                not isinstance(execution, BenchmarkExecution)
                or not execution.verifications
            ):
                continue

            for verification in execution.verifications:
                verification_stats["total_verifications"] += 1
                verification_stats["verification_types"][verification.type] += 1

                if verification.score is not None:
                    verification_stats["score_distribution"].append(verification.score)
                    verification_stats["scores_by_type"][verification.type].append(
                        verification.score
                    )

        # Calculate statistics
        if verification_stats["score_distribution"]:
            verification_stats["average_score"] = statistics.mean(
                verification_stats["score_distribution"]
            )
            verification_stats["median_score"] = statistics.median(
                verification_stats["score_distribution"]
            )
            verification_stats["min_score"] = min(
                verification_stats["score_distribution"]
            )
            verification_stats["max_score"] = max(
                verification_stats["score_distribution"]
            )

            # Pass rate (assuming 5.0 is passing)
            passing_scores = [
                s for s in verification_stats["score_distribution"] if s >= 5.0
            ]
            verification_stats["pass_rate"] = (
                len(passing_scores)
                / len(verification_stats["score_distribution"])
                * 100
            )

        # Average score by type
        verification_stats["avg_score_by_type"] = {}
        for vtype, scores in verification_stats["scores_by_type"].items():
            if scores:
                verification_stats["avg_score_by_type"][vtype] = statistics.mean(scores)

        return verification_stats

    def analyze_task_performance(self) -> Dict[str, Any]:
        """Analyze performance by task."""
        task_stats = defaultdict(
            lambda: {
                "attempts": 0,
                "successes": 0,
                "failures": 0,
                "scores": [],
                "execution_times": [],
                "agents_used": Counter(),
            }
        )

        for execution in self.executions:
            task_id = execution.task_id
            task_stats[task_id]["attempts"] += 1

            # Since we don't have error field, count all as successes
            task_stats[task_id]["successes"] += 1

            if execution.duration_ms:
                task_stats[task_id]["execution_times"].append(execution.duration_ms)

            if execution.agent_traces:
                task_stats[task_id]["agents_used"][
                    execution.agent_traces[0].agent_name
                ] += 1

            # Collect verification scores
            if isinstance(execution, BenchmarkExecution) and execution.verifications:
                for verification in execution.verifications:
                    if verification.score is not None:
                        task_stats[task_id]["scores"].append(verification.score)

        # Calculate task-level statistics
        task_summary = {}
        for task_id, stats in task_stats.items():
            summary = {
                "task_id": task_id,
                "attempts": stats["attempts"],
                "success_rate": stats["successes"] / stats["attempts"] * 100
                if stats["attempts"] > 0
                else 0,
                "avg_score": statistics.mean(stats["scores"])
                if stats["scores"]
                else None,
                "avg_execution_time": statistics.mean(stats["execution_times"])
                if stats["execution_times"]
                else None,
                "most_used_agent": stats["agents_used"].most_common(1)[0][0]
                if stats["agents_used"]
                else None,
            }
            task_summary[task_id] = summary

        return task_summary

    def print_summary(
        self,
        message_stats: Dict,
        agent_stats: Dict,
        verification_stats: Dict,
        task_stats: Dict,
    ) -> None:
        """Print formatted summary of analytics."""

        # Overall Summary
        self.console.print("\n[bold blue]═══ BENCHMARK RUN ANALYTICS ═══[/bold blue]")
        self.console.print(f"[cyan]Benchmark Run ID:[/cyan] {self.benchmark_run_id}")
        self.console.print(f"[cyan]Total Executions:[/cyan] {len(self.executions)}")

        # Agent Statistics
        self.console.print("\n[bold green]📊 Agent Statistics[/bold green]")
        agent_table = Table(show_header=True, header_style="bold magenta")
        agent_table.add_column("Metric", style="cyan")
        agent_table.add_column("Value", style="white")

        agent_table.add_row("Total Traces", str(agent_stats["total_traces"]))
        agent_table.add_row("Unique Agents", str(len(agent_stats["agents"])))
        agent_table.add_row("Unique Models", str(len(agent_stats["models"])))
        agent_table.add_row(
            "Success Rate",
            f"{agent_stats['completion_status'].get('success', 0) / agent_stats['total_traces'] * 100:.1f}%",
        )

        if agent_stats.get("avg_execution_time_ms"):
            agent_table.add_row(
                "Avg Execution Time", f"{agent_stats['avg_execution_time_ms']:.0f} ms"
            )
            agent_table.add_row(
                "Median Execution Time",
                f"{agent_stats['median_execution_time_ms']:.0f} ms",
            )

        self.console.print(agent_table)

        # Agent Distribution
        self.console.print("\n[bold]Agent Distribution:[/bold]")
        for agent, count in agent_stats["agents"].most_common():
            self.console.print(f"  • {agent}: {count} executions")

        # Message History Statistics
        self.console.print("\n[bold green]💬 Message History Analytics[/bold green]")
        msg_table = Table(show_header=True, header_style="bold magenta")
        msg_table.add_column("Metric", style="cyan")
        msg_table.add_column("Value", style="white")

        msg_table.add_row("Total Messages", str(message_stats["total_messages"]))
        msg_table.add_row(
            "Avg Messages per Trace",
            f"{message_stats.get('average_conversation_length', 0):.1f}",
        )
        msg_table.add_row(
            "Min/Max Messages",
            f"{message_stats.get('min_conversation_length', 0)}/{message_stats.get('max_conversation_length', 0)}",
        )

        if message_stats.get("average_message_length"):
            msg_table.add_row(
                "Avg Message Length",
                f"{message_stats['average_message_length']:.0f} chars",
            )

        self.console.print(msg_table)

        # Message Role Distribution
        self.console.print("\n[bold]Message Role Distribution:[/bold]")
        for role, count in message_stats["message_role_distribution"].most_common():
            percentage = (
                count / message_stats["total_messages"] * 100
                if message_stats["total_messages"] > 0
                else 0
            )
            self.console.print(f"  • {role}: {count} ({percentage:.1f}%)")

        # Tool Usage
        if message_stats["tool_calls"]:
            self.console.print("\n[bold]Top Tool Calls:[/bold]")
            for tool, count in message_stats["tool_calls"].most_common(10):
                self.console.print(f"  • {tool}: {count} calls")

        # Verification Results
        if verification_stats["total_verifications"] > 0:
            self.console.print("\n[bold green]✅ Verification Results[/bold green]")
            ver_table = Table(show_header=True, header_style="bold magenta")
            ver_table.add_column("Metric", style="cyan")
            ver_table.add_column("Value", style="white")

            ver_table.add_row(
                "Total Verifications", str(verification_stats["total_verifications"])
            )
            ver_table.add_row(
                "Average Score", f"{verification_stats.get('average_score', 0):.2f}"
            )
            ver_table.add_row(
                "Pass Rate (≥5.0)", f"{verification_stats.get('pass_rate', 0):.1f}%"
            )
            ver_table.add_row(
                "Score Range",
                f"{verification_stats.get('min_score', 0):.1f} - {verification_stats.get('max_score', 0):.1f}",
            )

            self.console.print(ver_table)

            # Score by verification type
            if verification_stats.get("avg_score_by_type"):
                self.console.print("\n[bold]Average Score by Type:[/bold]")
                for vtype, avg_score in verification_stats["avg_score_by_type"].items():
                    self.console.print(f"  • {vtype}: {avg_score:.2f}")

        # Task Performance Summary (top 10 by attempts)
        self.console.print("\n[bold green]📋 Task Performance (Top 10)[/bold green]")
        task_table = Table(show_header=True, header_style="bold magenta")
        task_table.add_column("Task ID", style="cyan")
        task_table.add_column("Attempts", style="white")
        task_table.add_column("Success Rate", style="white")
        task_table.add_column("Avg Score", style="white")
        task_table.add_column("Avg Time (ms)", style="white")

        # Sort tasks by number of attempts
        sorted_tasks = sorted(
            task_stats.items(), key=lambda x: x[1]["attempts"], reverse=True
        )[:10]

        for task_id, stats in sorted_tasks:
            task_table.add_row(
                task_id,
                str(stats["attempts"]),
                f"{stats['success_rate']:.1f}%",
                f"{stats['avg_score']:.2f}" if stats["avg_score"] else "N/A",
                f"{stats['avg_execution_time']:.0f}"
                if stats["avg_execution_time"]
                else "N/A",
            )

        self.console.print(task_table)

    def export_detailed_data(self, filename: str = "benchmark_analytics.json") -> None:
        """Export detailed analytics data to JSON file."""
        message_stats = self.analyze_message_history()
        agent_stats = self.analyze_agent_traces()
        verification_stats = self.analyze_verification_results()
        task_stats = self.analyze_task_performance()

        # Convert Counter objects to dict for JSON serialization
        export_data = {
            "benchmark_run_id": self.benchmark_run_id,
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_executions": len(self.executions),
                "unique_tasks": len(task_stats),
                "unique_agents": len(agent_stats["agents"]),
                "overall_success_rate": agent_stats["completion_status"].get(
                    "success", 0
                )
                / agent_stats["total_traces"]
                * 100
                if agent_stats["total_traces"] > 0
                else 0,
            },
            "message_analytics": {
                **message_stats,
                "message_role_distribution": dict(
                    message_stats["message_role_distribution"]
                ),
                "tool_calls": dict(message_stats["tool_calls"]),
            },
            "agent_analytics": {
                **agent_stats,
                "agents": dict(agent_stats["agents"]),
                "models": dict(agent_stats["models"]),
                "tools_available": dict(agent_stats["tools_available"]),
                "code_execution_environments": dict(
                    agent_stats["code_execution_environments"]
                ),
                "completion_status": dict(agent_stats["completion_status"]),
                "error_types": dict(agent_stats["error_types"]),
            },
            "verification_analytics": {
                **verification_stats,
                "verification_types": dict(verification_stats["verification_types"]),
                "scores_by_type": {
                    k: list(v) for k, v in verification_stats["scores_by_type"].items()
                },
            },
            "task_performance": task_stats,
        }

        with open(filename, "w") as f:
            json.dump(export_data, f, indent=2, default=str)

        self.console.print(
            f"\n[green]✓ Detailed analytics exported to: {filename}[/green]"
        )

    def run(self) -> None:
        """Run the complete analytics pipeline."""
        # Fetch data
        self.fetch_executions()

        if not self.executions:
            self.console.print("[red]No executions found for this benchmark run![/red]")
            return

        # Analyze data
        message_stats = self.analyze_message_history()
        agent_stats = self.analyze_agent_traces()
        verification_stats = self.analyze_verification_results()
        task_stats = self.analyze_task_performance()

        # Print summary
        self.print_summary(message_stats, agent_stats, verification_stats, task_stats)

        # Export detailed data
        self.export_detailed_data()

        # Additional analysis: Find interesting patterns
        self.console.print("\n[bold yellow]🔍 Interesting Patterns[/bold yellow]")

        # Find tasks with highest failure rate
        failed_tasks = [
            (tid, stats)
            for tid, stats in task_stats.items()
            if stats["success_rate"] < 50 and stats["attempts"] > 1
        ]
        if failed_tasks:
            self.console.print("\n[bold]Tasks with High Failure Rate (>50%):[/bold]")
            for task_id, stats in sorted(
                failed_tasks, key=lambda x: x[1]["success_rate"]
            )[:5]:
                self.console.print(
                    f"  • {task_id}: {stats['success_rate']:.1f}% success rate ({stats['attempts']} attempts)"
                )

        # Find most time-consuming tasks
        time_consuming = [
            (tid, stats["avg_execution_time"])
            for tid, stats in task_stats.items()
            if stats["avg_execution_time"] and stats["avg_execution_time"] > 30000
        ]
        if time_consuming:
            self.console.print("\n[bold]Most Time-Consuming Tasks (>30s):[/bold]")
            for task_id, avg_time in sorted(
                time_consuming, key=lambda x: x[1], reverse=True
            )[:5]:
                self.console.print(f"  • {task_id}: {avg_time / 1000:.1f}s average")

        # Show sample message from first execution
        if (
            self.executions
            and self.executions[0].agent_trace
            and self.executions[0].agent_traces[0].message_history
        ):
            self.console.print(
                "\n[bold]Sample Message History (First Execution):[/bold]"
            )
            messages = (
                self.executions[0].agent_traces[0].message_history[:3]
            )  # Show first 3 messages
            for i, msg in enumerate(messages):
                # Messages are LangChain BaseMessage instances
                msg_type = msg.type
                role_map = {
                    "system": "system",
                    "human": "user",
                    "ai": "assistant",
                    "tool": "tool",
                }
                role = role_map.get(msg_type, msg_type)
                content = msg.content

                if isinstance(content, str):
                    preview = content[:200] + "..." if len(content) > 200 else content
                    preview = preview.replace("\n", " ")
                else:
                    preview = f"[Structured content with {len(content)} items]"
                self.console.print(f"  Message {i + 1} ({role}): {preview}")


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="Analyze benchmark run traces")
    parser.add_argument(
        "--benchmark-run-id",
        default="benchmark_20250905_063726_1e053adb",
        help="Benchmark run ID to analyze",
    )
    parser.add_argument(
        "--list-runs", action="store_true", help="List available benchmark runs"
    )
    parser.add_argument(
        "--export-messages",
        action="store_true",
        help="Export full message history to separate file",
    )

    args = parser.parse_args()

    if args.list_runs:
        # List available benchmark runs
        with Ocean() as ocean:
            console = Console()

            # Query for unique benchmark runs
            runs = ocean.db.execute("""
                SELECT DISTINCT benchmark_run_id, COUNT(*) as execution_count,
                       MIN(started_at) as first_execution, MAX(started_at) as last_execution
                FROM executions
                WHERE benchmark_run_id IS NOT NULL
                GROUP BY benchmark_run_id
                ORDER BY last_execution DESC 
                LIMIT 20
            """)

            if runs:
                console.print("\n[bold blue]Available Benchmark Runs:[/bold blue]")
                table = Table(show_header=True, header_style="bold magenta")
                table.add_column("Benchmark Run ID", style="cyan")
                table.add_column("Executions", style="white")
                table.add_column("First Execution", style="white")
                table.add_column("Last Execution", style="white")

                for run in runs:
                    # Show full benchmark run ID
                    table.add_row(
                        run["benchmark_run_id"],
                        str(run["execution_count"]),
                        str(run["first_execution"])[:19]
                        if run["first_execution"]
                        else "N/A",
                        str(run["last_execution"])[:19]
                        if run["last_execution"]
                        else "N/A",
                    )

                console.print(table)
            else:
                console.print("[red]No benchmark runs found in the database.[/red]")
        return

    # Export message history if requested
    if args.export_messages:
        analytics = BenchmarkAnalytics(args.benchmark_run_id)
        analytics.fetch_executions()
        if analytics.executions:
            messages_data = []
            for i, execution in enumerate(analytics.executions):
                if execution.agent_traces and execution.agent_traces[0].message_history:
                    messages_data.append(
                        {
                            "execution_index": i,
                            "task_id": execution.task_id,
                            "agent_name": execution.agent_traces[0].agent_name,
                            "model": execution.agent_traces[0].model,
                            "message_count": len(
                                execution.agent_traces[0].message_history
                            ),
                            "messages": execution.agent_traces[0].message_history,
                        }
                    )

            filename = f"message_history_{args.benchmark_run_id[:20]}.json"
            with open(filename, "w") as f:
                json.dump(messages_data, f, indent=2, default=str)

            console = Console()
            console.print(f"\n[green]✓ Message history exported to: {filename}[/green]")
        return

    analytics = BenchmarkAnalytics(args.benchmark_run_id)
    analytics.run()


if __name__ == "__main__":
    main()
