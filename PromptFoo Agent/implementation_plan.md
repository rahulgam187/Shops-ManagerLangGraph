# LLMJudge — A LangGraph-Powered Agentic Testing Workflow

A **framework-agnostic** testing agent built with **LangGraph**. It discovers any agent, generates evaluation criteria + test cases, runs them, and then critically analyzes whether each test verdict (pass/fail) is **actually correct** — reframing tests until the suite is trustworthy.

## Core Insight: The Loop Fixes Tests, Not the Agent

The judge doesn't try to make the pass rate go up. It makes the **test verdicts accurate**.

```
❌ WRONG:  "Pass rate is 60% → generate more tests until it's 90%"
✅ RIGHT:  "Are these passes REAL passes? Are these failures REAL failures?"
```

### Result Classification

| Verdict | Agent Output | Classification | Action |
|:---|:---|:---|:---|
| ✅ Pass | Actually correct | **True Positive** | Keep test as-is |
| ❌ Fail | Actually wrong | **True Negative** | Keep test — this is a real finding about the agent |
| ✅ Pass | Actually wrong | **False Positive** ⚠️ | Assertion too lenient → tighten |
| ❌ Fail | Actually correct | **False Negative** ⚠️ | Assertion wrong or too strict → reframe |

The loop runs until **zero false positives and zero false negatives** — meaning every verdict in the suite is trustworthy. The final pass rate then becomes a **true measurement** of the target agent's quality.

```mermaid
graph LR
    RUN["⚡ Run Tests"] --> AN["🔍 Analyze<br/>every result"]
    AN --> CL["📊 Classify:<br/>TP / TN / FP / FN"]
    CL -->|"FP or FN exist"| FIX["🔧 Reframe<br/>tests & assertions"]
    FIX --> RUN
    CL -->|"All TP + TN"| DONE["✅ Suite is<br/>trustworthy"]
    DONE --> RPT["📋 Report<br/>TRUE pass rate"]

    style AN fill:#dc2626,color:#fff
    style CL fill:#f59e0b,color:#000
    style FIX fill:#4f46e5,color:#fff
    style DONE fill:#059669,color:#fff
```

---

## Three Usage Modes

```bash
# 🤖 Full Auto — AI generates evals + tests + everything
python LLMJudge.py --target target.yaml

# 👤 Human-Guided — you define criteria, AI generates tests
python LLMJudge.py --target target.yaml --evals evals.yaml

# 🔄 Hybrid — AI generates evals.yaml for you to review first
python LLMJudge.py --target target.yaml --generate-evals
```

---

## LangGraph Architecture

```mermaid
graph TD
    START(("▶ START")) --> DISCOVER["🔍 discover_node"]
    DISCOVER --> CHECK_EVALS{"evals.yaml<br/>provided?"}
    CHECK_EVALS -->|"No"| GEN_EVALS["📏 gen_evals_node"]
    CHECK_EVALS -->|"Yes"| LOAD_EVALS["📏 load_evals_node"]
    GEN_EVALS --> PAUSE_CHECK{"--generate-evals?"}
    PAUSE_CHECK -->|"Yes"| HALT(("⏸ END<br/>Review evals.yaml"))
    PAUSE_CHECK -->|"No"| GEN_PROVIDER
    LOAD_EVALS --> GEN_PROVIDER["⚙️ gen_provider_node"]
    GEN_PROVIDER --> GEN_TESTS["📝 gen_tests_node"]
    GEN_TESTS --> RUN_EVAL["⚡ run_eval_node"]
    RUN_EVAL --> ANALYZE["🔍 analyze_node<br/>(classify TP/TN/FP/FN)"]
    ANALYZE --> DECIDE{"Any FP or FN<br/>remaining?"}
    DECIDE -->|"Yes + iterations left"| REFRAME["🔧 reframe_node<br/>(fix tests/assertions)"]
    REFRAME --> RUN_EVAL
    DECIDE -->|"No — suite is clean"| REPORT["📋 report_node"]
    DECIDE -->|"Max iterations reached"| REPORT
    REPORT --> DONE(("✅ END"))

    style START fill:#4f46e5,color:#fff
    style ANALYZE fill:#dc2626,color:#fff
    style DECIDE fill:#f59e0b,color:#000
    style REFRAME fill:#4f46e5,color:#fff
    style REPORT fill:#059669,color:#fff
```

### JudgeState (TypedDict)

```python
class JudgeState(TypedDict):
    # Config
    target_config: dict
    evals_path: Optional[str]
    generate_evals_only: bool

    # Discovery
    agent_profile: dict              # What the agent does, its domain, rules
    eval_criteria: list[dict]        # Human or AI-generated criteria
    ground_truth: dict               # Domain data (e.g., shop_hours.json)

    # Generation
    provider_code: str
    test_cases: list[dict]           # Current test suite
    promptfoo_config: dict

    # Analysis (the key part)
    iteration: int
    max_iterations: int              # default 5
    results: list[dict]              # Raw promptfoo results
    classifications: list[dict]      # Each result classified as TP/TN/FP/FN
    true_positives: list[dict]       # Correct passes
    true_negatives: list[dict]       # Correct failures (real agent issues)
    false_positives: list[dict]      # Passes that shouldn't pass → tighten
    false_negatives: list[dict]      # Fails that shouldn't fail → reframe
    iteration_history: list[dict]    # Tracks convergence across iterations

    # Output
    report: str
```

---

## Proposed Changes

All files in `C:\Users\siris\OneDrive\Documents\AntiGrav\PromptFooAgent`

---

### Entry Point + State

#### [NEW] [LLMJudge.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/LLMJudge.py)
Main entry point. Builds the LangGraph `StateGraph`, parses CLI args, invokes the graph.

#### [NEW] [state.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/state.py)
- `JudgeState` TypedDict (as above)
- Pydantic models: `AgentProfile`, `EvalCriterion`, `TestCase`, `ResultClassification`, `FailureReport`

---

### Graph Nodes

#### [NEW] [nodes/\_\_init\_\_.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/__init__.py)
Exports all nodes + routing functions.

#### [NEW] [nodes/discover.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/discover.py)
**`discover_node(state) → dict`**
- Reads source files from target project
- Sends to Gemini → structured `AgentProfile`
- Loads ground truth files
- Caches `agent_profile.json`

#### [NEW] [nodes/gen_evals.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/gen_evals.py)
**`gen_evals_node(state) → dict`** — AI generates baseline eval criteria from agent profile
**`load_evals_node(state) → dict`** — Loads human-provided `evals.yaml`

#### [NEW] [nodes/gen_provider.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/gen_provider.py)
**`gen_provider_node(state) → dict`** — Generates `provider.py` from `target.yaml`

#### [NEW] [nodes/gen_tests.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/gen_tests.py)
**`gen_tests_node(state) → dict`** — AI generates seed test cases (~15–20) from profile + criteria + ground truth. Writes `promptfooconfig.yaml`.

#### [NEW] [nodes/run_eval.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/run_eval.py)
**`run_eval_node(state) → dict`** — Runs `npx promptfoo eval --output results.json --no-cache`, parses results.

#### [NEW] [nodes/analyze.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/analyze.py)
**`analyze_node(state) → dict`** — The critical brain. For **every** test result (both passing and failing):
1. Takes the test query, the agent's actual output, and the promptfoo verdict
2. Cross-references against `ground_truth` + `eval_criteria` + `agent_profile`
3. Asks Gemini: *"Given what this agent is supposed to do and the ground truth data, is this verdict correct?"*
4. Classifies each result:
   - **True Positive**: Test passed, and the output is genuinely correct → ✅ keep
   - **True Negative**: Test failed, and the output is genuinely wrong → ✅ keep (this is a real finding about the agent)
   - **False Positive**: Test passed, but the output is actually wrong → ⚠️ assertion was too lenient
   - **False Negative**: Test failed, but the output is actually correct → ⚠️ assertion was wrong or too strict
5. Returns categorized lists: `true_positives`, `true_negatives`, `false_positives`, `false_negatives`

#### [NEW] [nodes/reframe.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/reframe.py)
**`reframe_node(state) → dict`** — Fixes the test suite based on analysis:
- For **false positives**: Tightens assertions (adds missing `contains` checks, strengthens `llm-rubric` criteria, adds `not-contains` for wrong content the agent produced)
- For **false negatives**: Loosens or rewrites assertions (removes overly strict `contains` checks, adjusts `llm-rubric` rubrics, fixes expected values)
- May also generate **new** test cases to cover gaps discovered during analysis
- Updates `test_cases` and rewrites `promptfooconfig.yaml`

#### [NEW] [nodes/report.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/report.py)
**`report_node(state) → dict`** — Generates `test_report.md`:
- Convergence history (FP/FN count per iteration)
- Final **true pass rate** (only counting TP and TN)
- All real findings (true negatives = genuine agent issues)
- Test suite quality metrics
- Recommendations

#### [NEW] [nodes/routing.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/nodes/routing.py)
- **`route_after_discovery(state)`**: → `"gen_evals"` or `"load_evals"`
- **`route_after_evals(state)`**: → `END` (if `--generate-evals`) or `"gen_provider"`
- **`route_after_analysis(state)`**: → `"reframe"` if FP/FN exist AND iterations left, → `"report"` otherwise

---

### Configuration & Utilities

#### [NEW] [config.py](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/config.py)
Gemini client, YAML/JSON helpers, defaults (`max_iterations=5`, `model="gemini-2.5-flash"`)

#### [NEW] [target.yaml](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/target.yaml)
Pre-filled ShoeShop demo

#### [NEW] [evals.yaml](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/evals.yaml)
Pre-filled ShoeShop demo (optional)

#### [NEW] [requirements.txt](file:///C:/Users/siris/OneDrive/Documents/AntiGrav/PromptFooAgent/requirements.txt)
`langgraph`, `langchain-core`, `google-genai`, `pyyaml`, `pydantic`

---

## Example: How Analysis Works

Say the agent is asked *"Is the shoe shop open at 5pm Friday?"* and responds *"Yes, Shoe Shop is open"*.

| Scenario | Ground Truth | Promptfoo Verdict | Classification | Action |
|:---|:---|:---|:---|:---|
| Shoe Shop closes at 5pm (exclusive) | Closed at 5pm | ✅ Pass (assertion: `contains "open"`) | **False Positive** ⚠️ | Tighten: assert should check for "closed" at exactly 5pm |
| Shoe Shop is open 9-5 | Open at 4:59pm | ❌ Fail (assertion: `contains "closes at 05:00 PM"` but output says "closes today at 05:00 PM") | **False Negative** ⚠️ | Reframe: use `icontains "05:00 PM"` instead of exact match |
| Shoe Shop is open 9-5 | Open at 3pm | ✅ Pass | **True Positive** ✅ | Keep |
| Shoe Shop closed Sunday | Closed | ❌ Fail + output says "Yes, open" | **True Negative** ✅ | Keep — real agent bug found |

---

## User Review Required

> [!IMPORTANT]
> **Dependencies**: `langgraph`, `langchain-core`, `google-genai`, `pyyaml`, `pydantic` + Node.js ≥18 for promptfoo.

> [!IMPORTANT]
> **API Key**: `GEMINI_API_KEY` needed. The analyze node makes one Gemini call per iteration reviewing all results, so quota usage scales with test count × iterations.

## Verification Plan

### Automated
1. `python LLMJudge.py --target target.yaml` — full-auto against ShoeShop
2. Verify `test_report.md` shows FP/FN count decreasing across iterations
3. Verify final report distinguishes real agent issues (TN) from test issues (FP/FN)

### Manual
- `npx promptfoo view` to browse results
- Review classifications to confirm the judge correctly identified FP vs FN vs TP vs TN
