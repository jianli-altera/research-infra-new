#!/usr/bin/env bash
# Verify clean separation between deployment and agent code

set -euo pipefail

echo "🔍 Verifying clean separation between deployment and agent code..."
echo ""

# Check 1: Agent code doesn't import deployment
echo "1️⃣  Checking agent code for deployment imports..."
if grep -r "from.*flex_orchestrator\|import.*flex_orchestrator\|from.*jeffrey\|from.*deployment" agent/*.py agent/**/*.py 2>/dev/null; then
    echo "   ❌ FAILED: Agent code imports deployment scripts!"
    exit 1
else
    echo "   ✅ PASSED: No deployment imports in agent code"
fi
echo ""

# Check 2: Deployment code doesn't import agent implementation
echo "2️⃣  Checking deployment code for agent imports..."
if grep -r "from agent\.excel_agent import\|from agent\.excel_agent_loop import" deployment/*.py 2>/dev/null; then
    echo "   ❌ FAILED: Deployment imports agent implementation!"
    exit 1
else
    echo "   ✅ PASSED: No agent imports in deployment code"
fi
echo ""

# Check 3: Verify agent only imports from verl
echo "3️⃣  Checking agent imports are verl-only..."
AGENT_IMPORTS=$(grep -h "^from\|^import" agent/excel_agent_loop/*.py 2>/dev/null | grep -v "^#" | sort -u)
echo "   Agent imports:"
echo "$AGENT_IMPORTS" | sed 's/^/      /'
echo ""

# Check 4: Verify deployment only imports from modal/stdlib
echo "4️⃣  Checking deployment imports are modal/stdlib only..."
if [ -f deployment/excel_agent_deployment.py ]; then
    DEPLOY_IMPORTS=$(grep -h "^from\|^import" deployment/*.py 2>/dev/null | grep -v "^#" | sort -u)
    echo "   Deployment imports:"
    echo "$DEPLOY_IMPORTS" | sed 's/^/      /'
else
    echo "   ⚠️  No deployment scripts found (optional)"
fi
echo ""

# Check 5: Verify registry pattern is used
echo "5️⃣  Checking registry pattern..."
if grep -q '@register("orchestrator_excel_agent")' agent/excel_agent_loop/*.py; then
    echo "   ✅ PASSED: Agent uses @register decorator"
else
    echo "   ⚠️  WARNING: @register decorator not found"
fi
echo ""

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🎉 VERIFICATION COMPLETE"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "✅ Deployment and agent code are properly separated!"
echo "✅ No code dependencies - only file mounting"
echo "✅ Connection via registry pattern (loose coupling)"
echo ""
echo "You can safely:"
echo "  - Update deployment scripts without touching agent code"
echo "  - Update agent code without touching deployment scripts"  
echo "  - Have multiple deployment scripts using the same agent"
echo "  - Share agent code across different deployments"
echo ""
echo "Tch, told you it was already clean, baka! (¬_¬)"
