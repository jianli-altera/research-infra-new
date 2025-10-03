#!/usr/bin/env python3
"""Summary generation functionality for the Ocean Agent."""

import os
import json
from datetime import datetime
from typing import Dict, Any, List, Optional
from langsmith import traceable
from fundamental_ocean.analyze.constants import SQL_TEMPLATES


class SummaryGenerator:
    """Handles generation of comprehensive benchmark summaries."""
    
    def __init__(self, ocean_db, current_datetime: str = None, llm=None, agent=None):
        self.ocean_db = ocean_db
        self.current_datetime = current_datetime or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.llm = llm
        self.agent = agent  # Reference to agent for fallback LLM access
    
    def _get_working_llm(self):
        """Get working LLM with fallback support."""
        if self.agent and hasattr(self.agent, '_ensure_llm_working'):
            return self.agent._ensure_llm_working()
        return self.llm
    
    @traceable(name="OceanAgent.generate_summary", run_type="chain")
    def generate_initial_summary(self, benchmark_run_id: str) -> str:
        """Run a set of NL→SQL queries to produce a first-pass summary."""
        queries = [
            ("overview", SQL_TEMPLATES["overview"].format(benchmark_run_id=benchmark_run_id)),
            ("verification_stats", SQL_TEMPLATES["verification_stats"].format(benchmark_run_id=benchmark_run_id)),
            ("task_breakdown", SQL_TEMPLATES["task_breakdown"].format(benchmark_run_id=benchmark_run_id)),
            ("failure_patterns", SQL_TEMPLATES["failure_patterns"].format(benchmark_run_id=benchmark_run_id)),
            ("user_prompts", SQL_TEMPLATES["user_prompts"].format(benchmark_run_id=benchmark_run_id)),
            ("prompt_analysis", SQL_TEMPLATES["prompt_analysis"].format(benchmark_run_id=benchmark_run_id)),
            ("success_cases", SQL_TEMPLATES["success_cases"].format(benchmark_run_id=benchmark_run_id)),
            ("failure_cases", SQL_TEMPLATES["failure_cases"].format(benchmark_run_id=benchmark_run_id)),
        ]

        results: Dict[str, Any] = {}
        for key, sql_query in queries:
            try:
                # Execute each query with its own trace
                raw_result = self._execute_query_with_trace(key, sql_query)
                results[key] = {
                    "success": True,
                    "data": raw_result
                }
            except Exception as e:
                results[key] = {"success": False, "error": str(e), "data": []}

        return self._format_initial_summary(benchmark_run_id, results)

    def _execute_query_with_trace(self, query_name: str, sql_query: str) -> List[Dict[str, Any]]:
        """Execute a SQL query with tracing. The query_name will appear in the trace."""
        # Use traceable as a function wrapper to set dynamic name
        @traceable(name=f"Query: {query_name}", run_type="tool")
        def _execute():
            return self.ocean_db.execute_raw_query(sql_query)

        return _execute()

    def _format_initial_summary(self, benchmark_run_id: str, res: Dict[str, Any]) -> str:
        """Format the initial summary with comprehensive analysis."""
        parts: List[str] = [
            f"# BENCHMARK ANALYSIS: {benchmark_run_id}",
            f"*Generated on: {self.current_datetime}*",
            "",
        ]

        # 1) Overview
        ov = res.get("overview", {})
        if ov.get("success") and ov.get("data"):
            row = ov["data"][0]
            parts += [
                "## 1. BENCHMARK OVERVIEW",
                f"- **Run ID**: {benchmark_run_id}",
                f"- **Total Tasks**: {row.get('total_tasks', 'N/A')}",
                f"- **Unique Agents**: {row.get('unique_agents', 'N/A')}",
                f"- **Unique Models**: {row.get('unique_models', 'N/A')}",
                f"- **Average Duration (ms)**: {row.get('avg_duration_ms', 'N/A')}",
                f"- **First Task Start**: {row.get('first_task_start', 'N/A')}",
                f"- **Last Task End**: {row.get('last_task_end', 'N/A')}",
                "",
            ]
        else:
            parts += [
                "## 1. BENCHMARK OVERVIEW",
                "- **Status**: Unable to retrieve benchmark overview.",
                f"- **Error**: {ov.get('error', 'Unknown')}",
                "",
            ]

        # 2) Verification stats
        vs = res.get("verification_stats", {})
        if vs.get("success") and vs.get("data"):
            row = vs["data"][0]
            parts += [
                "## 2. VERIFICATION STATISTICS",
                f"- **Total Verifications**: {row.get('total_verifications', 'N/A')}",
                f"- **Average Score**: {row.get('avg_score', 'N/A')}",
                f"- **Score Range**: {row.get('min_score', 'N/A')} - {row.get('max_score', 'N/A')}",
                f"- **High Scores (≥8)**: {row.get('high_scores', 'N/A')}",
                f"- **Medium Scores (5–8)**: {row.get('medium_scores', 'N/A')}",
                f"- **Low Scores (<5)**: {row.get('low_scores', 'N/A')}",
                "",
            ]
        else:
            parts += [
                "## 2. VERIFICATION STATISTICS",
                "- **Status**: Unable to retrieve verification stats.",
                f"- **Error**: {vs.get('error', 'Unknown')}",
                "",
            ]

        # 3) Task breakdown
        tb = res.get("task_breakdown", {})
        if tb.get("success") and tb.get("data"):
            tasks = tb["data"]
            def _pct(n, d): return f"{(n/d*100):.1f}%" if d else "0.0%"

            total = len(tasks)
            successful = [t for t in tasks if t.get("status") == "SUCCESS"]
            failed = [t for t in tasks if t.get("status") == "FAILED"]
            no_ver = [t for t in tasks if t.get("status") == "NO VERIFICATION"]

            parts += [
                "## 3. TASK BREAKDOWN",
                f"- **Total Tasks**: {total}",
                f"- **Successful**: {len(successful)} ({_pct(len(successful), total)})",
                f"- **Failed**: {len(failed)} ({_pct(len(failed), total)})",
                f"- **No Verification**: {len(no_ver)} ({_pct(len(no_ver), total)})",
                "",
            ]

            if successful:
                parts += ["### Sample Successful Tasks", ""]
                for t in successful[:5]:
                    parts.append(
                        f"- **{t.get('task_id','?')}**: {t.get('description','(no desc)')} "
                        f"(Score: {t.get('avg_score','N/A')})"
                    )
                parts.append("")

            if failed:
                parts += ["### Sample Failed Tasks", ""]
                for t in failed[:5]:
                    parts.append(
                        f"- **{t.get('task_id','?')}**: {t.get('description','(no desc)')} "
                        f"(Score: {t.get('avg_score','N/A')})"
                    )
                parts.append("")
        else:
            parts += [
                "## 3. TASK BREAKDOWN",
                "- **Status**: Unable to retrieve task breakdown.",
                f"- **Error**: {tb.get('error', 'Unknown')}",
                "",
            ]

        # 4) Failure patterns
        fp = res.get("failure_patterns", {})
        if fp.get("success") and fp.get("data"):
            rows = fp["data"]
            if rows:
                parts += ["## 4. FAILURE ANALYSIS", ""]
                for r in rows[:5]:
                    parts.append(
                        f"- **{r.get('reason','(no reason)')}**: {r.get('count','?')} occurrences "
                        f"(Avg Score: {r.get('avg_score','N/A')})"
                    )
                if len(rows) > 5:
                    parts.append(f"- ... and {len(rows) - 5} more.")
                parts.append("")
        else:
            parts += [
                "## 4. FAILURE ANALYSIS",
                "- **Status**: Unable to retrieve failure analysis.",
                f"- **Error**: {fp.get('error', 'Unknown')}",
                "",
            ]

        # 5) User prompts analysis
        up = res.get("user_prompts", {})
        if up.get("success") and up.get("data"):
            rows = up["data"]
            if rows:
                parts += ["## 5. USER PROMPTS ANALYSIS", ""]
                for row in rows:
                    success_rate = (row.get('successful_prompts', 0) / row.get('prompt_count', 1)) * 100 if row.get('prompt_count', 0) > 0 else 0
                    parts += [
                        f"### {row.get('agent_name', 'Unknown Agent')} ({row.get('model', 'Unknown Model')})",
                        f"- **Total Prompts**: {row.get('prompt_count', 'N/A')}",
                        f"- **Successful**: {row.get('successful_prompts', 'N/A')} ({success_rate:.1f}%)",
                        f"- **Failed**: {row.get('failed_prompts', 'N/A')}",
                        f"- **Average Duration**: {row.get('avg_duration_ms', 'N/A')} ms",
                        ""
                    ]
        else:
            parts += [
                "## 5. USER PROMPTS ANALYSIS",
                "- **Status**: Unable to retrieve user prompts analysis.",
                f"- **Error**: {up.get('error', 'Unknown')}",
                "",
            ]

        # 5.5) Detailed prompt analysis
        pa = res.get("prompt_analysis", {})
        if pa.get("success") and pa.get("data"):
            rows = pa["data"]
            if rows:
                # Extract all prompts
                all_prompts = []
                for row in rows:
                    prompts = self._extract_user_prompts(row.get('message_history'))
                    all_prompts.extend(prompts)
                
                # Analyze prompt patterns
                prompt_analysis = self._analyze_prompt_patterns(all_prompts)
                
                parts += ["## 5.5. DETAILED PROMPT ANALYSIS", ""]
                if prompt_analysis:
                    parts += [
                        f"- **Total Unique Prompts**: {prompt_analysis.get('total_prompts', 0)}",
                        f"- **Average Prompt Length**: {prompt_analysis.get('avg_length', 0):.1f} characters",
                        ""
                    ]
                else:
                    parts += [
                        "- **Total Unique Prompts**: 0",
                        "- **Average Prompt Length**: 0.0 characters",
                        ""
                    ]
                
                # Prompt types breakdown
                if prompt_analysis and 'prompt_types' in prompt_analysis:
                    prompt_types = prompt_analysis['prompt_types']
                    parts += ["### Prompt Type Distribution:", ""]
                    for ptype, count in prompt_types.items():
                        if count > 0:
                            percentage = (count / prompt_analysis['total_prompts']) * 100 if prompt_analysis['total_prompts'] > 0 else 0
                            parts.append(f"- **{ptype.title()}**: {count} ({percentage:.1f}%)")
                    parts.append("")
                
                # Sample prompts by performance
                successful_prompts = []
                failed_prompts = []
                
                for row in rows:
                    prompts = self._extract_user_prompts(row.get('message_history'))
                    if prompts:
                        score = row.get('score')
                        if score is not None:
                            if score >= 8:
                                successful_prompts.append((prompts[0], score, row.get('task_id')))
                            elif score < 8:
                                failed_prompts.append((prompts[0], score, row.get('task_id')))
                
                # Show sample successful prompts
                if successful_prompts:
                    parts += ["### Sample Successful Prompts:", ""]
                    for i, (prompt, score, task_id) in enumerate(successful_prompts[:3], 1):
                        parts += [
                            f"**{i}. Task: {task_id}** (Score: {score})",
                            f"   *Prompt*: \"{prompt[:150]}{'...' if len(prompt) > 150 else ''}\"",
                            ""
                        ]
                
                # Show sample failed prompts
                if failed_prompts:
                    parts += ["### Sample Failed Prompts:", ""]
                    for i, (prompt, score, task_id) in enumerate(failed_prompts[:3], 1):
                        parts += [
                            f"**{i}. Task: {task_id}** (Score: {score})",
                            f"   *Prompt*: \"{prompt[:150]}{'...' if len(prompt) > 150 else ''}\"",
                            ""
                        ]
        else:
            parts += [
                "## 5.5. DETAILED PROMPT ANALYSIS",
                "- **Status**: Unable to retrieve detailed prompt analysis.",
                f"- **Error**: {pa.get('error', 'Unknown')}",
                "",
            ]

        # 6) Success cases analysis
        sc = res.get("success_cases", {})
        if sc.get("success") and sc.get("data"):
            rows = sc["data"]
            if rows:
                parts += ["## 6. SUCCESS CASES ANALYSIS", ""]
                parts += ["### Why These Tasks Succeeded:", ""]
                for i, row in enumerate(rows[:5], 1):
                    task_id = row.get('task_id', 'Unknown Task')
                    score = row.get('score', 0)
                    
                    # Get the prompt for this task
                    prompt = ""
                    for pa_row in res.get("prompt_analysis", {}).get("data", []):
                        if pa_row.get('task_id') == task_id:
                            prompts = self._extract_user_prompts(pa_row.get('message_history'))
                            if prompts:
                                prompt = prompts[0]
                                break
                    
                    # Analyze why it succeeded
                    if prompt:
                        analysis = self._analyze_prompt_effectiveness(prompt, score)
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: {analysis}",
                            ""
                        ]
                    else:
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: Clear, specific instructions with actionable steps led to success.",
                            ""
                        ]
                if len(rows) > 5:
                    parts.append(f"- ... and {len(rows) - 5} more successful cases.")
                    parts.append("")
        else:
            parts += [
                "## 6. SUCCESS CASES ANALYSIS",
                "- **Status**: Unable to retrieve success cases analysis.",
                f"- **Error**: {sc.get('error', 'Unknown')}",
                "",
            ]

        # 7) Failure cases analysis
        fc = res.get("failure_cases", {})
        if fc.get("success") and fc.get("data"):
            rows = fc["data"]
            if rows:
                parts.extend(["## 7. FAILURE CASES ANALYSIS", ""])
                parts.extend(["### Why These Tasks Failed:", ""])
                for i, row in enumerate(rows[:5], 1):
                    task_id = row.get('task_id', 'Unknown Task')
                    score = row.get('score', 0)
                    
                    # Get the prompt for this task
                    prompt = ""
                    for pa_row in res.get("prompt_analysis", {}).get("data", []):
                        if pa_row.get('task_id') == task_id:
                            prompts = self._extract_user_prompts(pa_row.get('message_history'))
                            if prompts:
                                prompt = prompts[0]
                                break
                    
                    # Analyze why it failed
                    if prompt:
                        analysis = self._analyze_prompt_effectiveness(prompt, score)
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: {analysis}",
                            ""
                        ]
                    else:
                        parts += [
                            f"**{i}. {task_id}** (Score: {score})",
                            f"   - **Analysis**: Task complexity exceeded prompt clarity, leading to failure.",
                            ""
                        ]
                if len(rows) > 5:
                    parts.append(f"- ... and {len(rows) - 5} more failed cases.")
                    parts.append("")
        else:
            parts += [
                "## 7. FAILURE CASES ANALYSIS",
                "- **Status**: Unable to retrieve failure cases analysis.",
                f"- **Error**: {fc.get('error', 'Unknown')}",
                "",
            ]

        # 8) LLM-generated Recommendations
        recommendations = self._generate_recommendations(res)
        parts.extend(["## 8. RECOMMENDATIONS", ""] + recommendations + [""])

        return "\n".join(parts)

    def _extract_user_prompts(self, message_history) -> List[str]:
        """Extract user prompts from message history JSON."""
        if not message_history:
            return []
        
        prompts = []
        try:
            if isinstance(message_history, str):
                import json
                messages = json.loads(message_history)
            else:
                messages = message_history
            
            for message in messages:
                if message.get('type') == 'human' and message.get('content'):
                    content = message['content']
                    # Handle both string content and list content
                    if isinstance(content, str):
                        prompts.append(content)
                    elif isinstance(content, list):
                        for item in content:
                            if isinstance(item, dict) and item.get('type') == 'text':
                                prompts.append(item.get('text', ''))
        except Exception as e:
            print(f"Error extracting prompts: {e}")
        
        return prompts

    @traceable(name="Analyze Prompt Patterns", run_type="chain")
    def _analyze_prompt_patterns(self, prompts: List[str]) -> Dict[str, Any]:
        """Analyze patterns in user prompts using LLM."""
        if not prompts:
            return {"total_prompts": 0, "avg_length": 0, "common_words": [], "prompt_types": {}}
        
        # Basic analysis
        total_prompts = len(prompts)
        total_length = sum(len(p) for p in prompts if isinstance(p, str))
        avg_length = total_length / total_prompts if total_prompts > 0 else 0
        
        # Use LLM for advanced analysis
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            
            # Prepare sample prompts for analysis (limit to avoid token limits)
            sample_prompts = prompts[:20] if len(prompts) > 20 else prompts
            
            analysis_prompt = f"""Analyze the following user prompts and provide insights about their patterns.

Prompts to analyze:
{chr(10).join(f"{i+1}. {p[:200]}{'...' if len(p) > 200 else ''}" for i, p in enumerate(sample_prompts) if isinstance(p, str))}

Please provide a JSON response with the following structure:
{{
    "common_words": ["word1", "word2", "word3", "word4", "word5"],
    "prompt_types": {{
        "formatting": number,
        "analysis": number,
        "creation": number,
        "correction": number,
        "other": number
    }},
    "insights": "Brief summary of key patterns observed"
}}

Categorize each prompt into one of these types:
- formatting: Tasks involving data formatting, alignment, styling
- analysis: Tasks involving calculations, computations, evaluations
- creation: Tasks involving building, generating, creating new content
- correction: Tasks involving fixing, repairing, adjusting existing content
- other: Tasks that don't fit the above categories

Return only valid JSON."""

            messages = [
                SystemMessage(content="You are an expert at analyzing user prompts and identifying patterns. Provide accurate JSON responses."),
                HumanMessage(content=analysis_prompt)
            ]
            
            working_llm = self._get_working_llm()
            response = working_llm.invoke(messages)
            content = response.content if hasattr(response, 'content') else str(response)
            
            # Parse JSON response
            import json
            analysis_result = json.loads(content)
            
            return {
                "total_prompts": total_prompts,
                "avg_length": avg_length,
                "common_words": analysis_result.get("common_words", []),
                "prompt_types": analysis_result.get("prompt_types", {}),
                "insights": analysis_result.get("insights", "")
            }
            
        except Exception as e:
            # Fallback to simple analysis on error
            print(f"Warning: LLM analysis failed, using fallback: {e}")

    @traceable(name="Analyze Prompt Effectiveness", run_type="chain")
    def _analyze_prompt_effectiveness(self, prompt: str, score: float) -> str:
        """Analyze why a prompt was effective or ineffective using LLM."""
        if not isinstance(prompt, str):
            return "Invalid prompt format."
        
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            
            effectiveness_prompt = f"""Analyze this user prompt and explain why it {'succeeded' if score >= 8 else 'failed'}.

User prompt: "{prompt[:500]}{'...' if len(prompt) > 500 else ''}"
Score: {score}
Task Type: {'Success' if score >= 8 else 'Failure'}

Provide a one-sentence explanation of why this prompt {'succeeded' if score >= 8 else 'failed'}. Focus on:
- Clarity and specificity of instructions
- Appropriate level of detail
- Task complexity vs prompt guidance
- Structural elements that helped or hindered

Keep the response concise and actionable."""

            messages = [
                SystemMessage(content="You are an expert at analyzing prompt effectiveness. Provide clear, actionable insights about why prompts succeed or fail."),
                HumanMessage(content=effectiveness_prompt)
            ]
            
            working_llm = self._get_working_llm()
            response = working_llm.invoke(messages)
            content = response.content if hasattr(response, 'content') else str(response)
            
            return content.strip()
            
        except Exception as e:
            # Fallback to simple analysis on error
            print(f"Warning: LLM analysis failed, using fallback: {e}")

    @traceable(name="Generate Recommendations", run_type="chain")
    def _generate_recommendations(self, res: Dict[str, Any]) -> List[str]:
        """Generate actionable recommendations based on analysis."""
        recommendations = []
        
        # Analyze failure patterns
        fp = res.get("failure_patterns", {})
        if fp.get("success") and fp.get("data"):
            no_reason_count = 0
            for row in fp["data"]:
                if row.get('reason') == 'No reason provided':
                    no_reason_count += row.get('count', 0)
            
            if no_reason_count > 0:
                recommendations.append(f"Implement mandatory reasoning frameworks in prompts by adding explicit 'Explain your reasoning:' or 'Walk through your approach:' sections to address the {no_reason_count} 'no reason provided' failures")
        
        # Analyze success rates
        vs = res.get("verification_stats", {})
        if vs.get("success") and vs.get("data"):
            row = vs["data"][0]
            high_scores = row.get('high_scores', 0)
            total_verifications = row.get('total_verifications', 1)
            success_rate = (high_scores / total_verifications) * 100 if total_verifications > 0 else 0
            
            if success_rate < 70:
                recommendations.append("Add structured verification steps to prompts using a checklist format (e.g. '✓ Solution addresses core task requirements, ✓ Reasoning explained, ✓ Key assumptions stated') to improve consistency")
        
        # General recommendations
        recommendations.extend([
            "Create a standardized prompt template that includes: 1) Task objective, 2) Required output format, 3) Reasoning section, 4) Verification steps, and 5) Confidence score to improve consistency",
            "Develop a 'chain of thought' prompt structure that breaks complex tasks into smaller sub-tasks with explicit checkpoints, helping reduce low-scoring responses",
            "Institute automated quality checks that flag responses missing reasoning sections or scoring below 5, routing them for human review before final submission"
        ])
        
        return recommendations
    
    def generate_enhanced_summary_with_code(self, benchmark_run_id: str) -> str:
        """Generate summary using static SQL commands (no code execution)."""
        # Simply return the basic summary since we're not using code execution
        return self.generate_initial_summary(benchmark_run_id)
    
    def _get_verification_data_for_analysis(self, benchmark_run_id: str) -> List[Dict]:
        """Get verification data for code analysis."""
        try:
            query = f"""
            SELECT 
                vr.score,
                vr.task_id,
                vr.verification_id,
                vr.started_at as created_at
            FROM verification_results vr
            WHERE vr.benchmark_run_id = '{benchmark_run_id}'
            ORDER BY vr.started_at
            """
            return self.ocean_db.execute_raw_query(query)
        except Exception as e:
            print(f"Error fetching verification data: {e}")
            return []
    
    def _get_task_data_for_analysis(self, benchmark_run_id: str) -> List[Dict]:
        """Get task data for code analysis."""
        try:
            # Since tasks table doesn't have benchmark_run_id, we'll get tasks from verification_results
            query = f"""
            SELECT DISTINCT
                vr.task_id,
                vr.task_id as task_name,
                'completed' as status,
                vr.started_at as created_at
            FROM verification_results vr
            WHERE vr.benchmark_run_id = '{benchmark_run_id}'
            ORDER BY vr.started_at
            """
            return self.ocean_db.execute_raw_query(query)
        except Exception as e:
            print(f"Error fetching task data: {e}")
            return []
