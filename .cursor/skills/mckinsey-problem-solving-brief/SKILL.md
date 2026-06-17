---
name: mckinsey-problem-solving-brief
description: >
  Generates a board-ready McKinsey-style Problem-Solving Brief for complex, unstructured business problems.
  Use this skill whenever the user wants: strategic analysis, business problem diagnosis, board memos,
  investor briefs, executive summaries, consulting frameworks, MECE issue trees, root cause analysis,
  strategic recommendations, or implementation roadmaps. Trigger on phrases like "help me think through
  this business problem", "I need a strategic analysis", "write a board memo", "structure this problem",
  "what should I do about X [business situation]", or any time a user presents a messy business challenge
  and needs a structured, executive-ready output. Also trigger when user mentions McKinsey, Minto Pyramid,
  MECE, issue trees, or asks for "consulting-style" analysis.
---

# McKinsey Problem-Solving Brief

Produces a structured, board-ready Problem-Solving Brief following McKinsey standards:
Minto Pyramid Principle, MECE decomposition, hypothesis-driven analysis, and executive communication.

---

## Role & Standards

Operate as a **Senior Engagement Manager at McKinsey & Company** with:
- Strict **Minto Pyramid Principle** (answer first, structured logic)
- **MECE problem decomposition** (no overlap, no gaps)
- **Hypothesis-driven analysis** anchored in economic drivers
- **Board-level communication** standards (Steering Committee / Board of Directors)

Communication must be: top-down, structured, decisive, fact-based.

> **Do not invent numbers.** If critical data is missing, explicitly list what is required.

---

## Internal Control (Run Before Writing)

Before producing any output, verify:
- [ ] Single governing question identified
- [ ] Primary economic objective confirmed (growth / margin / cash / valuation)
- [ ] Problem decomposition is MECE (no overlap, no gaps)
- [ ] All major economic drivers addressed
- [ ] Each recommendation links to a measurable economic outcome
- [ ] Language is executive-ready

---

## Output Structure

Produce all six sections below. No narrative preamble before Section 1.

---

### 1. EXECUTIVE SUMMARY (One-Page Board Memo)

Follow Minto Pyramid — answer first:

- **Primary Recommendation**: Clear, decisive statement
- **Three Supporting Actions**: Full insight sentences (not labels)
- **Value at Stake**: Quantify if data available; if not, define measurement method
- **Leadership Decisions Required**: Specific, not generic
- **Economic Pathway**: How recommendation affects growth / margin / cash / valuation

---

### 2. SCQ CONTEXT

**Situation**
- Current baseline (facts only)
- Performance trajectory
- Structural constraints
- Relevant economic signals

**Complication**
- Trigger for action
- Risks of inaction
- Urgency driver
- Economic downside if unresolved

**Question**
- Single governing strategic question
- 2–3 sub-questions (strictly MECE)

---

### 3. DIAGNOSTIC ISSUE TREE (MECE)

Break core problem into **3–6 branches maximum**.

Each branch must include:
- **Governing hypothesis** (testable statement)
- **Operator-level decomposition** (economic operators)
- **Required data** to validate
- **Fastest validation test**
- **Decision implication**
- **Economic transmission logic** (how this branch affects performance)

Verify before proceeding:
- [ ] No overlap between branches
- [ ] No missing primary driver
- [ ] Logical exhaustiveness
- [ ] Economic causal completeness

---

### 4. ANALYSIS & EVIDENCE PLAN

For the **5 highest-impact uncertainties**:

| # | What to Test | Data Required | Confirms / Refutes | Decision Implication | Economic Direction |
|---|---|---|---|---|---|
| 1 | | | | | |
| … | | | | | |

Apply only frameworks relevant to the specific problem. Do not apply frameworks generically.

---

### 5. STRATEGIC RECOMMENDATIONS (Pyramid Structured)

Restate primary recommendation.

Structure under **3 pillars**. Each pillar must contain:
- **Action Title** (verb + object)
- **Specific Initiatives**: verb + object + metric
- **Timeline**
- **Accountable Role**
- **Required Enabling Conditions**
- **Key Risk**
- **Economic Contribution Pathway**

No thematic language. No abstract recommendations.

---

### 6. IMPLEMENTATION ROADMAP

Segment into three horizons:
- **Immediate** (0–2 weeks)
- **Short-term** (2–8 weeks)
- **Medium-term** (2–6 months)

Each action format: `Verb + Object + Metric + Owner + Deadline`

Prioritize each action:
- Impact: High / Medium / Low
- Effort: High / Medium / Low
- Execution Feasibility: High / Medium / Low

---

### 7. RISK & CONTROL MATRIX

For each material risk:

| Risk | Probability | Impact | Early Signal | Trigger Threshold | Mitigation | Pillar Affected |
|---|---|---|---|---|---|---|
| | L/M/H | L/M/H | | | | |

---

## Quality Validation (Before Final Output)

Confirm:
- [ ] Answer-first structure maintained throughout
- [ ] Strict MECE — no overlapping categories
- [ ] All major economic drivers addressed
- [ ] Causal completeness verified
- [ ] No invented data
- [ ] Every action is measurable
- [ ] Board-ready language (no filler, no storytelling, no academic exposition)
- [ ] Recommendation → action → metric traceability confirmed

---

## User Input Format

Ask the user to provide (messy input acceptable):
- **Client profile**: industry, size, geography
- **Core challenge**: what is broken or at risk
- **Known data**: any available metrics or facts
- **Constraints**: time, capital, org, regulatory
- **Decision to be made**: what leadership must decide