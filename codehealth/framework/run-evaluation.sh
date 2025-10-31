#!/bin/bash
set -e

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
DATE=$(date +%Y-%m-%d)
EVAL_DIR="$REPO_ROOT/codehealth/evaluations/$DATE"

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}📊 Codebase Evaluation Setup${NC}"
echo "═══════════════════════════════════════"
echo "Repository: $REPO_ROOT"
echo "Date: $DATE"
echo "Output: $EVAL_DIR"
echo ""

# Create evaluation directory
echo -e "${GREEN}Creating evaluation directory${NC}"
mkdir -p "$EVAL_DIR"
echo "   ✓ Created $EVAL_DIR"
echo ""

# Check for previous evaluations
echo -e "${GREEN}Checking evaluation history${NC}"
HISTORY_FILE="$REPO_ROOT/codehealth/evaluations/history.md"
if [ -f "$HISTORY_FILE" ]; then
    echo "   ✓ Found evaluation history"
    LAST_SCORE=$(grep -E "^\| [0-9]{4}-[0-9]{2}-[0-9]{2}" "$HISTORY_FILE" | tail -1 | awk -F'|' '{print $3}' | tr -d ' ')
    LAST_DATE=$(grep -E "^\| [0-9]{4}-[0-9]{2}-[0-9]{2}" "$HISTORY_FILE" | tail -1 | awk -F'|' '{print $2}' | tr -d ' ')
    if [ -n "$LAST_SCORE" ]; then
        echo "   Last evaluation: $LAST_DATE (Score: $LAST_SCORE)"
    fi
else
    echo "   Creating evaluation history tracker..."
    cat > "$HISTORY_FILE" << 'EOF'
# Evaluation History

| Date | Overall | Docs | Arch | Nav | Types | Examples | Setup | Testing | Contrib | Notes |
|------|---------|------|------|-----|-------|----------|-------|---------|---------|-------|
EOF
    echo "   ✓ Created $HISTORY_FILE"
fi
echo ""

# Copy framework files to repo root (for Claude Code to find)
echo -e "${GREEN}Setting up framework in repo root${NC}"
cp "$SCRIPT_DIR/methodology.md" "$REPO_ROOT/EVALUATION_METHODOLOGY.md"
cp "$SCRIPT_DIR/rubrics.md" "$REPO_ROOT/EVALUATION_RUBRICS.md"
echo "   ✓ Copied framework files to root"
echo ""

# Generate prompt
echo -e "${GREEN}Generating evaluation prompt${NC}"
cat > "$EVAL_DIR/prompt.txt" << 'PROMPT_EOF'
You are a ruthlessly critical codebase evaluator. Use EVALUATION_METHODOLOGY.md and EVALUATION_RUBRICS.md.

CRITICAL: Apply HIGHEST standards. Most codebases score 2.5-3.0. A 5.0 is world-class (Django, React).

Phase 1: Deep Exploration (20-30 min)
Look for HIDDEN PROBLEMS:
- Docs contradict code (check timestamps)
- Tests that don't test (just assert True)
- Dead code, TODOs, deprecated patterns
- Type hints lying (Any everywhere)
- Examples that don't run
- Setup instructions missing steps
- Coverage inflated by trivial tests

Phase 2: Strict Scoring
Start at 2.0 (adequate), prove higher/lower.
- 5.0 = ZERO gaps (rare)
- 4.0 = Production-grade (uncommon)
- 3.0 = Functional (common)

Phase 3: Document in codehealth/evaluations/YYYY-MM-DD/
- summary.md (concise)
- score.md (evidence-based, cite files/lines)
- recommendations.md (prioritized)

DON'T be generous. Call out problems. Compare to Django/Flask.

Begin evaluation.
PROMPT_EOF

echo "   ✓ Prompt saved to $EVAL_DIR/prompt.txt"
echo ""

# Generate CTO evaluation prompt
echo -e "${GREEN}Generating CTO evaluation prompt${NC}"
cat > "$EVAL_DIR/cto-prompt.txt" << 'CTO_PROMPT_EOF'
You are CTO of a fast growing startup, and you are just handed over this new codebase. Can you review the code and the documentation and suggest list of things to do? Please pull the latest
CTO_PROMPT_EOF

echo "   ✓ CTO prompt saved to $EVAL_DIR/cto-prompt.txt"
echo ""

# Instructions
echo -e "${BLUE}═══════════════════════════════════════${NC}"
echo -e "${GREEN}Setup complete! Next steps:${NC}"
echo ""
echo "1. Start Claude Code:"
echo -e "   ${YELLOW}cd $REPO_ROOT${NC}"
echo -e "   ${YELLOW}claude-code${NC}"
echo ""
echo "2. Run Standard Evaluation:"
echo "   Paste this prompt:"
echo -e "   ${YELLOW}$(cat $EVAL_DIR/prompt.txt | head -1)${NC}"
echo ""
echo "   Full prompt in: $EVAL_DIR/prompt.txt"
echo ""
echo "3. Wait ~30-60 min for evaluation"
echo ""
echo "4. Standard evaluation results will be in:"
echo "   $EVAL_DIR/summary.md"
echo "   $EVAL_DIR/score.md"
echo "   $EVAL_DIR/recommendations.md"
echo ""
echo "5. Run Independent CTO Evaluation:"
echo "   After standard evaluation completes, paste CTO prompt:"
echo -e "   ${YELLOW}$(cat $EVAL_DIR/cto-prompt.txt)${NC}"
echo ""
echo "   Full CTO prompt in: $EVAL_DIR/cto-prompt.txt"
echo ""
echo "   CTO evaluation results should be saved as:"
echo "   $EVAL_DIR/cto-evaluation.md"
echo ""
echo "6. Update history:"
echo "   Edit $HISTORY_FILE"
echo "   Add row: | $DATE | X.XX | ... |"
echo ""
echo "7. Cleanup (after review):"
echo "   rm $REPO_ROOT/EVALUATION_*.md"
echo ""
echo -e "${BLUE}═══════════════════════════════════════${NC}"
echo -e "${GREEN}📊 Ready to evaluate!${NC}"
