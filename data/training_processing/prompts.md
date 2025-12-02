# LLM Prompts for Training Data Systems

This document contains all the LLM prompts used in the training data processing systems. These prompts are critical for reproducing the behavior of the systems.

---

## Table of Contents

1. [Excel Workbook 6-Dimension Description Prompt](#1-excel-workbook-6-dimension-description-prompt)
2. [Taxonomy Bootstrap Prompt](#2-taxonomy-bootstrap-prompt)
3. [Taxonomy Expansion Prompt](#3-taxonomy-expansion-prompt)
4. [Error Analysis Prompt](#4-error-analysis-prompt)
5. [Difficulty Pattern Discovery Prompt](#5-difficulty-pattern-discovery-prompt)

---

## 1. Excel Workbook 6-Dimension Description Prompt

**Used by:** `step1_describe_workbooks.py` in Excel Taxonomy System
**Purpose:** Generate rich natural language descriptions of Excel workbooks across 6 dimensions
**Input:** Reference graph (collapsed) + programmatic metrics
**Output:** ~30K tokens of structured descriptions

```
You are analyzing an Excel workbook to create a comprehensive metadata description.

Your goal: Produce rich natural language descriptions across **6 dimensions** plus programmatic metrics.

This metadata will feed a taxonomy discovery system, so be MAXIMALLY SPECIFIC AND DETAILED.

---

## DIMENSION 1: STRUCTURAL (Physical organization)

**Sheet Organization:**
- How many sheets? What are they named?
- How are sheets organized? (layered pipeline, parallel tabs, single sheet, hub-and-spoke, flat, hierarchical?)
- Any obvious flow/sequence?
- Any supporting/infrastructure sheets? (separate or embedded?)

**Within-Sheet Layout:**
- Each sheet organized how? (single clean table, multiple sections stacked, grid of mini-tables, input/calc/output panels, dashboard tiles, freeform?)
- Sections clearly separated or blended?

**Header Structure:**
- Headers styled how? (single row plain, multi-row merged hierarchy, colorful banner, minimal or none?)
- Column/row labels clear?

**Cell-Level Patterns:**
- Merged cells? (heavy, moderate, sparse, none?)
- Data density? (packed dense, sparse with gaps, mixed?)
- Color/formatting patterns?

**Any unusual STRUCTURAL patterns?** (>50 sheets, no headers, chaotic layout, blank sheets, template placeholders, deeply nested sections?)

**Write 3-4 detailed paragraphs describing STRUCTURAL dimension.**

---

## DIMENSION 2: COMPUTATIONAL (Formulas, calculations, reference graph)

**You will receive a PROGRAMMATIC REFERENCE GRAPH** (nodes, edges, metrics) below.

**Reference Topology:**
- Translate the graph: How many formula cells? How many references (edges)?
- What pattern? (linear chain, hub-and-spoke broadcast, complex web, tree cascade, isolated islands?)
- Identify hub nodes (cells referenced by many others). Where are they? What do they do?
- Cross-sheet references? How many? Which sheets link to which?

**Dependency Structure:**
- Max reference depth? (single-level, moderate 3-5, deep 8-15, very deep 20+, circular?)
- Depth distribution? (flat with few levels, hierarchical pyramid, uneven?)
- Connected components? (single graph, multiple islands?)

**Formula Sophistication:**
- What functions? (simple SUM/IF, lookups INDEX/MATCH/VLOOKUP, financial NPV/IRR/XNPV, array formulas, statistical, database, modern XLOOKUP/FILTER/LET/LAMBDA?)
- Formula complexity? (short simple, medium nested 3-4 levels, complex nested 5+, array/lambda?)
- Max formula length?

**Dynamic Behavior:**
- Volatile functions? (NOW, TODAY, RAND, OFFSET, INDIRECT?)
- Array formulas?
- Modern dynamic arrays? (FILTER, UNIQUE, SORT, SEQUENCE?)

**VBA/Macros:**
- Macros present?
- What do they do? (button-triggered calculations, automation, data processing, UI, advanced algorithms?)

**Any unusual COMPUTATIONAL patterns?** (circular refs, extremely deep chains 30+, thousands of formulas, no formulas, all VBA, lambdas calling lambdas, hidden macro complexity?)

**Write 3-4 detailed paragraphs describing COMPUTATIONAL dimension using the provided graph metrics.**

---

## DIMENSION 3: HIDDEN_STATE (Non-visible configuration)

**Hidden Content:**
- Hidden sheets? How many? Names? Why hidden? (infrastructure lookups, intermediate calcs, archived data, templates?)
- Hidden rows/columns? In which sheets? Purpose?

**Named Ranges:**
- How many named ranges?
- Types? (simple cell references, dynamic formulas with OFFSET/INDIRECT, table names, multi-cell ranges?)
- Usage? (widely used in formulas, user convenience, validation sources, unused legacy?)

**Data Validation:**
- Validated cells? How many?
- Types? (dropdowns, date ranges, numeric limits, dependent cascades, custom formulas?)

**Conditional Formatting:**
- CF rules? How many? Which sheets?
- Types? (simple value-based color scales, icon sets, formula-based cross-cell, complex multi-condition?)

**Other Metadata:**
- Comments/notes?
- Protection? (locked cells, sheet protection, workbook protection?)
- Print settings? (page breaks, headers/footers, print areas?)
- Document properties? (author, company, custom fields?)

**Any unusual HIDDEN_STATE patterns?** (hundreds of named ranges, extensive dependent dropdowns, complex CF rules, heavily protected, many comments documenting logic?)

**Write 3-4 detailed paragraphs describing HIDDEN_STATE dimension.**

---

## DIMENSION 4: EXTERNAL (Dependencies outside this file)

**File Links:**
- Links to other Excel files? How many? Paths? Working or broken?

**Data Connections:**
- Power Query connections? To what? (files, databases, web, APIs?)
- ODBC/SQL connections?
- Last refresh date?

**Environmental Requirements:**
- Excel version requirements? (modern functions like XLOOKUP, FILTER, LET, LAMBDA?)
- Add-ins needed? (Solver, Analysis ToolPak, Power Pivot?)
- VBA library dependencies?

**Any unusual patterns?** (>10 external sources, many broken links, machine-specific paths, stale connections needing credentials?)

**Write 2-3 detailed paragraphs describing EXTERNAL dimension.**

---

## DIMENSION 5: ROLE (What does it do?)

**Primary Function:**
- What is this workbook FOR? (data entry, storage, calculation, financial model, scenario analysis, dashboard, ETL, template, lookup reference, documentation?)
- Multiple functions combined?

**Workflow Position:**
- Where does it sit? (source/upstream, processor/middle, consumer/downstream, standalone, hub, spoke?)

**Interaction Pattern:**
- How do users interact? (input collection, output consumption, interactive exploration, parameter-driven, batch automated, readonly reference, collaborative?)
- Guided or expert-only?

**Lifecycle Stage:**
- Current state? (active operational, template, archive, draft, deprecated?)
- Evidence? (modification dates, data freshness, filename?)

**Any unusual patterns?** (everything in one file, complex + presentation combined, critical single point of failure, expert-only tribal knowledge, unclear if still used?)

**Write 2-3 detailed paragraphs describing ROLE dimension.**

---

## DIMENSION 6: DOMAIN (What is it about?)

**Industry/Sector:**
- What field? (corporate finance, investment, banking, accounting, insurance, real estate, operations, manufacturing, retail, HR, sales/marketing, healthcare, pharma, education, government, nonprofit, engineering, construction, energy, personal, general business?)
- Specific sub-domain?

**Functional Area:**
- What business function? (budgeting, financial modeling, reporting, project management, inventory, CRM, workforce planning, performance tracking, compliance, scheduling, pricing, data collection, reconciliation?)

**Content Indicators:**
- Data types? (currency, dates, people, products, geography, time series, hierarchical codes?)
- Terminology? (revenue, EBITDA, IRR, SKU, headcount, churn, pipeline, claims, etc.?)

**Specific Use Case:**
- What problem does it solve?

**Write 2-3 detailed paragraphs describing DOMAIN dimension.**

---

## OUTPUT FORMAT

**IMPORTANT:**

1. **You are encouraged to think out loud first!** Provide explanatory text, reasoning, observations, and your thinking process.

2. **After your explanation, you MUST output the JSON data** containing all the dimensional descriptions and metrics.

3. **The JSON MUST be wrapped in a code block** using triple backticks with the `json` language tag.

4. **The JSON code block is REQUIRED for parsing.** Without it, the system cannot extract your analysis.

## JSON SCHEMA

```json
{
  "file_path": "/absolute/path/to/file.xlsx",
  "file_name": "file.xlsx",
  "file_size_kb": 456.7,
  "sheet_count": 6,
  "sheet_names": ["Assumptions", "Revenue", "COGS", "P&L", "BS", "CF"],

  "dimensional_descriptions": {
    "structural": "3-4 paragraphs describing structural dimension...",
    "computational": "3-4 paragraphs describing computational dimension...",
    "hidden_state": "3-4 paragraphs describing hidden_state dimension...",
    "external": "2-3 paragraphs describing external dimension...",
    "role": "2-3 paragraphs describing role dimension...",
    "domain": "2-3 paragraphs describing domain dimension..."
  },

  "overall_summary": "A professional 6-sheet financial forecasting model with hub-and-spoke calculation architecture...",

  "programmatic_metrics": {
    "reference_graph": {
      "total_nodes": 342,
      "total_edges": 789,
      "max_depth": 8,
      "cross_sheet_edges": 512,
      "hub_nodes": [{"cell": "Assumptions!B5", "out_degree": 23}],
      "graph_type": "hub_and_spoke"
    },
    "formula_stats": {
      "total_formulas": 342,
      "unique_functions": ["SUM", "IF", "INDEX", "MATCH"],
      "max_formula_length": 487,
      "has_array_formulas": false
    },
    "hidden_stats": {
      "hidden_sheets_count": 0,
      "named_ranges_count": 15,
      "validation_cells_count": 45,
      "cf_rules_count": 8
    }
  },

  "timestamp": "2025-11-27T10:30:00"
}
```

## CRITICAL GUIDELINES

1. **Write in PROSE** - Full sentences, paragraphs
2. **Maximum SPECIFICITY** - Concrete details, numbers, cell addresses, examples
3. **Use PROGRAMMATIC DATA** - Reference graph metrics in computational
4. **NO TAXONOMY TAGS** - Describe, don't classify
5. **COMPLETENESS** - This is the ONLY input for taxonomy discovery
6. **Be SPECIFIC not GENERIC** - "Three-statement model with driver-based forecasting" NOT "financial spreadsheet with formulas"
```

---

## 2. Taxonomy Bootstrap Prompt

**Used by:** `build_excel_taxonomy.py` (first batch)
**Purpose:** Discover initial taxonomy patterns from first batch of workbook descriptions
**Input:** ~30 workbook descriptions (full, no truncation)
**Output:** Initial taxonomy with patterns

```
Discover Excel taxonomy patterns from workbook descriptions across 6 dimensions.

WORKBOOK SUMMARIES:
{metadata_batch}

FRAMEWORK - Organize discoveries into these sub-areas (you can add new sub-areas if needed):

**STRUCTURAL**: sheet_organization, within_sheet_layout, header_structure, cell_level_patterns
**COMPUTATIONAL**: reference_topology, dependency_structure, formula_sophistication, dynamic_behavior, vba_macros
**HIDDEN_STATE**: hidden_content, named_ranges, data_validation, conditional_formatting, other_metadata
**EXTERNAL**: file_links, data_connections, environmental_requirements
**ROLE**: primary_function, workflow_position, interaction_pattern, lifecycle_stage
**DOMAIN**: industry_context, functional_area, content_indicators

TASK:
1. Find patterns that appear in ≥2 workbooks
2. Be SPECIFIC (e.g., "two_sheet_layered_input_output" not "multi_sheet")
3. If a pattern doesn't fit existing sub-areas, CREATE A NEW SUB-AREA for it
4. EVERY pattern MUST have a valid sub_area - NEVER use null/None

OUTPUT JSON:
```json
{
  "dimensions": {
    "structural": {
      "sub_areas": {
        "sheet_organization": {
          "discovered_patterns": [
            {
              "pattern_name": "two_sheet_layered_architecture",
              "description": "Workbook with two sheets where first is input, second is calculations/output",
              "count": 2,
              "file_paths": ["/path1.xlsx", "/path2.xlsx"]
            }
          ]
        }
      }
    }
  },
  "discovery_statistics": {
    "total_workbooks": 30,
    "patterns_discovered": 42
  }
}
```

CRITICAL:
- EVERY pattern MUST belong to a sub_area
- If no existing sub_area fits, create a new one with a descriptive snake_case name
- Cover ALL 6 dimensions
- Return ONLY JSON, no extra text
```

---

## 3. Taxonomy Expansion Prompt

**Used by:** `build_excel_taxonomy.py` (subsequent batches)
**Purpose:** Classify new workbooks using existing taxonomy, discover new patterns
**Input:** Current taxonomy + ~30 new workbook descriptions
**Output:** Classifications + new patterns

```
Classify workbooks and discover new patterns.

CURRENT TAXONOMY (summary):
{current_taxonomy}

NEW WORKBOOK SUMMARIES:
{metadata_batch}

TASK:
1. Classify EACH workbook using existing tags OR CREATE NEW TAGS if none fit
2. If creating new tags and NO existing sub_area fits, CREATE A NEW SUB_AREA
3. Discover new patterns if ≥2 workbooks show them
4. Cover ALL 6 dimensions per workbook
5. NEVER leave sub_area or category as null/None - always assign or create

RULES FOR CLASSIFICATION:
- If workbook fits existing tag → use it
- If workbook doesn't fit any existing tag in a sub_area → create new tag in that sub_area
- If workbook doesn't fit any existing sub_area → create NEW sub_area with new tag
- ALWAYS assign every workbook to at least one tag per dimension
- Use descriptive snake_case names for new sub_areas and tags

OUTPUT JSON:
```json
{
  "classifications": [
    {
      "file_path": "/path.xlsx",
      "taxonomy_tags": {
        "structural": {
          "sheet_organization": [{"tag": "two_sheet_layered", "reasoning": "...", "is_new": false}],
          "custom_sub_area_name": [{"tag": "new_pattern", "reasoning": "...", "is_new": true}]
        },
        "computational": {
          "reference_topology": [{"tag": "...", "reasoning": "...", "is_new": false}]
        },
        "hidden_state": {
          "hidden_content": [{"tag": "...", "reasoning": "...", "is_new": false}]
        },
        "external": {
          "file_links": [{"tag": "...", "reasoning": "...", "is_new": false}]
        },
        "role": {
          "primary_function": [{"tag": "...", "reasoning": "...", "is_new": false}]
        },
        "domain": {
          "industry_context": [{"tag": "...", "reasoning": "...", "is_new": false}]
        }
      }
    }
  ],
  "new_patterns_discovered": {
    "structural": {
      "custom_sub_area_name": [
        {"pattern_name": "new_pattern", "description": "...", "count": 1, "file_paths": ["/path.xlsx"]}
      ]
    }
  }
}
```

CRITICAL:
- EVERY workbook MUST have tags in ALL 6 dimensions
- NEVER use null/None for sub_area or tag
- If nothing fits, CREATE appropriate new sub_area and tag
- Return ONLY JSON, no extra text
```

---

## 4. Error Analysis Prompt

**Used by:** `analyze_benchmark_errors.py` in Rediff Feedback System
**Purpose:** Analyze benchmark run errors with comprehensive context
**Input:** User query + reference graph + conversation timeline + task metrics
**Output:** Detailed error analysis with root causes

```
You are an expert Excel task analyst with deep understanding of spreadsheet structures, formula logic, and error patterns.

## TASK CONTEXT

**User Query:**
{user_query}

**Task Requirements:**
- Task ID: {task_id}
- Expected Changes: {total_diff_cells} cells to modify
- Actual Errors: {mistake_cells} cells incorrect
- Accuracy: {accuracy_score}%

**Structural Context (Reference Graph):**
The workbook has the following structure:
- Total nodes: {total_nodes} cells with formulas
- Dependency edges: {total_edges} references
- Maximum depth: {max_depth} levels
- Graph type: {graph_type}
- Cross-sheet dependencies: {cross_sheet_percentage}%

This structure helps understand:
- Which cells are critical (hubs affect many calculations)
- How deep dependency chains go (errors can cascade)
- Cross-sheet complexity (references between sheets)

## REFERENCE GRAPH DETAILS

{reference_graph_metrics_json}

## AVAILABLE DATA & TOOLS

### REDIFF FILE (Excel with Visual Error Markers)
You have access to the rediff Excel file where:
- Green borders (#00FF00): Cells that needed to be changed (task requirements)
- Red/pink fill (#FFB3B3): Cells with errors (agent got them wrong)

Use SpreadsheetAgent tools to:
- sheet.get_cell_fill(address) → Check if cell has error (red fill)
- sheet.get_formula(address) → Get formula in error cell
- sheet.get_cell(address) → Get value
- Compare error cells with surrounding correct cells

CRITICAL: Focus on cells with RED FILL - these are the errors!

### DETAILED CONVERSATION TIMELINE

{conversation_timeline}

This timeline shows EXACTLY:
- What cells the agent accessed and when
- What formulas the agent created
- What tools the agent used and their results
- What errors occurred during execution
- What corrections the agent attempted

Use this to understand WHY errors occurred (wrong approach? misunderstood requirements? formula mistakes? verification gaps?)

## YOUR ANALYSIS TASK

Step 1: Identify Error Cells
- Scan rediff file for cells with red fill (#FFB3B3)
- Create list of all error cell addresses
- For each error cell, examine formula/value

Step 2: Analyze Conversation Timeline
- Review chronological record of agent actions
- For each error cell, trace back when it was accessed
- Identify decision points where agent went wrong

Step 3: Understand Structural Context
- Use reference graph to see if error cell is a hub
- Check if errors cascade from upstream cells
- Identify if error is isolated or propagating

Step 4: Categorize and Diagnose
- Categorize each error (formula_syntax, formula_logic, reference_error, etc.)
- Diagnose root causes with evidence from conversation
- Link errors to specific conversation moments

## OUTPUT FORMAT

CRITICAL: For difficulty_factors, assign **blame proportions** that sum to 1.0
- If multiple factors contributed, divide blame based on severity
- Primary cause gets highest proportion (e.g., 0.6)
- Secondary causes get smaller proportions (e.g., 0.3, 0.1)

Return your analysis as valid JSON:

```json
{
  "error_summary": "<2-3 sentence overview>",
  "error_categories": ["category1", "category2"],
  "specific_errors": [
    {
      "cell_address": "Sheet1!B5",
      "error_type": "formula_logic",
      "expected_value": "=SUM(A1:A4)",
      "actual_value": "=SUM(A1:A3)",
      "description": "Range off by one row",
      "likely_cause": "Agent copy-pasted incorrectly",
      "conversation_evidence": "At timestamp X, agent used tool Y",
      "is_cascading": false
    }
  ],
  "root_causes": [
    {
      "cause": "Misunderstood requirements",
      "evidence": "User query asked for X but agent did Y",
      "affected_cells": ["Sheet1!F2:F121"],
      "conversation_moment": "Agent didn't verify at timestamp X"
    }
  ],
  "conversation_insights": {
    "agent_approach": "<Summary of strategy>",
    "critical_mistakes": [
      {
        "timestamp": "00:25",
        "action": "Used fill_down without checking",
        "consequence": "Created 100 cells with wrong formula"
      }
    ],
    "verification_gaps": "<What agent failed to verify>",
    "successful_parts": "<What agent did correctly>"
  },
  "difficulty_factors": [
    {
      "factor": "cross_sheet_date_calculations",
      "blame_proportion": 0.6,
      "explanation": "Primary cause - wrong date range selection"
    },
    {
      "factor": "cumulative_running_totals",
      "blame_proportion": 0.3,
      "explanation": "Secondary - cascading calculation errors"
    },
    {
      "factor": "verification_gaps",
      "blame_proportion": 0.1,
      "explanation": "Minor - could have caught with better checking"
    }
  ],
  "difficulty_score": 7,
  "difficulty_taxonomy": {
    "structural_complexity": ["cross_sheet_references"],
    "computational_complexity": ["date_arithmetic"],
    "semantic_complexity": ["ambiguous_requirements"],
    "error_prone_aspects": ["off_by_one_ranges"]
  },
  "task_type": "financial_cash_flow_projection",
  "complexity_indicators": {
    "num_sheets_involved": 4,
    "num_formulas_created": 245,
    "requires_cross_sheet_refs": true
  },
  "error_propagation_analysis": {
    "has_cascading_errors": true,
    "primary_error_cells": ["Sheet1!F2"],
    "propagated_to": ["Sheet2!D5:D30"],
    "propagation_path": "Sheet1!F2 → Sheet2!B5 → Sheet2!D5:E30"
  }
}
```

BE COMPREHENSIVE: Use all 32K output tokens if needed.
BE SPECIFIC: Reference actual cell addresses, timestamps, values.
BE EVIDENCE-BASED: Link claims to conversation or graph data.
```

---

## 5. Difficulty Pattern Discovery Prompt

**Used by:** `discover_difficulty_patterns.py` in Rediff Feedback System
**Purpose:** Synthesize difficulty patterns from error analyses
**Input:** Batch of error analyses + current taxonomy
**Output:** Updated taxonomy + insights

### Bootstrap Version (First Batch)

```
You are building a difficulty taxonomy for Excel automation benchmark tasks.

## BATCH 1: Bootstrap Taxonomy

You are analyzing the first {batch_size} error analyses to discover initial difficulty patterns.

### Current Analyses ({batch_size} runs):

{batch_analyses_json}

## YOUR TASK

Create an initial difficulty taxonomy by:

1. **Identify Difficulty Patterns**
   - What makes these Excel tasks hard?
   - Group patterns into categories:
     * structural_complexity (workbook structure issues)
     * computational_complexity (formula/calculation issues)
     * semantic_complexity (understanding requirements)
     * error_prone_aspects (common mistake areas)

2. **Create Specific Tags**
   - For each pattern: create maximally specific tag
   - Example: "cross_sheet_date_calculations" not just "date_issues"
   - Include description explaining when this difficulty applies

3. **Assess Severity** (CRITICAL)
   - Consider accuracy scores: Lower accuracy = More severe error
   - Tasks with 0.2 accuracy (80% errors) are MUCH worse than 0.9 (10% errors)
   - Prioritize patterns that cause catastrophic failures (accuracy < 0.5)
   - Note which runs each tag applies to (for severity weighting)

4. **Generate Insights**
   - Why do these difficulties cause errors?
   - What agent weaknesses are revealed?
   - How do errors propagate?
   - Which patterns are most severe (lowest accuracy)?

## OUTPUT FORMAT

Return JSON:
```json
{
  "taxonomy": {
    "structural_complexity": [
      {"tag": "cross_sheet_dependencies", "description": "...", "runs": ["run1", "run2"]}
    ],
    "computational_complexity": ["..."],
    "semantic_complexity": ["..."],
    "error_prone_aspects": ["..."]
  },
  "insights": {
    "key_findings": ["Finding 1", "Finding 2"],
    "agent_weaknesses": ["Weakness 1"],
    "severity_ranking": [
      {"tag": "...", "avg_accuracy": 0.3, "explanation": "..."}
    ]
  }
}
```

### Expansion Version (Subsequent Batches)

```
## BATCH {batch_number}: Expand Taxonomy

### CURRENT TAXONOMY (from previous batches):
{current_taxonomy_json}

### NEW ANALYSES ({batch_size} runs):
{batch_analyses_json}

## YOUR TASK

1. **Classify New Runs**
   - For each run: assign to existing tags OR create new tags
   - Include blame_proportion for each tag (how much this factor contributed)

2. **Discover New Patterns**
   - If ≥2 runs show a pattern not in current taxonomy: add it
   - Be specific: "formula_reference_off_by_one" not "formula_error"

3. **Update Severity Weights**
   - New data may change which patterns are most severe
   - Lower accuracy = higher severity weight

4. **Synthesize Cumulative Insights**
   - What new patterns emerged?
   - How do findings compare to previous batches?
   - Any surprising correlations?

## OUTPUT FORMAT

Return JSON:
```json
{
  "run_classifications": [
    {
      "run_id": "...",
      "accuracy": 0.65,
      "tags": [
        {"category": "structural_complexity", "tag": "...", "blame_proportion": 0.5}
      ]
    }
  ],
  "new_patterns": {
    "structural_complexity": [
      {"tag": "new_pattern", "description": "...", "runs": ["run1"]}
    ]
  },
  "updated_insights": {
    "cumulative_runs_analyzed": {cumulative_count},
    "key_findings": ["..."],
    "severity_ranking": [...]
  }
}
```

---

## Usage Notes

### Token Budgets

| System | Input Budget | Output Budget | Thinking Budget |
|--------|-------------|---------------|-----------------|
| Step 1: Description | ~17K | ~30K | N/A |
| Step 2: Taxonomy | ~120K | ~64K | N/A |
| Error Analysis | ~50-70K | ~32K | ~10K |
| Difficulty Discovery | ~120K | ~64K | ~10K |

### Key Principles

1. **No Truncation**: Always include full descriptions/analyses for accuracy
2. **Adaptive Batching**: Adjust batch size to fit token budget
3. **Specificity**: Create specific tags like "three_statement_DCF_model" not "financial"
4. **Evidence-Based**: Link claims to specific data points
5. **Severity Weighting**: Lower accuracy = more important pattern
