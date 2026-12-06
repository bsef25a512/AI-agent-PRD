"""Modules 2-5: requirement extraction/analysis, testing engine, PRD generator, self-validation.
Scores are computed HERE from the LLM's 0/1/2 ratings, not invented by the LLM."""
import os, json, re
from anthropic import Anthropic

MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
GOOD = ["feasible", "complete", "unambiguous", "correct", "consistent", "traceable", "verifiable"]  # 7 characteristics of good requirements
SPEC = ["correct", "unambiguous", "traceable", "modifiable"]  # 4 characteristics of a specification
CATS = "ambiguous|inconsistent|missing|incomplete|untestable|feasibility|duplicate"
DISCLAIMER = "Test cases are AI-generated designs. They were NOT executed against a real software system."

class AgentError(Exception): pass

SYSTEM = f"""You are a senior Software Requirements Engineer. Judge every requirement against the 7 characteristics of good requirements ({', '.join(GOOD)}) and the PRD as a specification against the 4 specification characteristics ({', '.join(SPEC)}; 'modifiable' = atomic, uniquely identified, non-redundant, easy to change).
Rules: understand the domain first; analyze requirements individually and together; never silently invent requirements, thresholds, or business rules (use placeholders like [TBD - stakeholder to confirm] and list them as open questions); separate DEFINITE missing requirements from POTENTIAL ones needing confirmation; only suggest scope-relevant additions; preserve original intent; distinguish genuine defects from optional improvements. Respond with ONLY valid JSON, no prose or code fences."""

def _client():
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise AgentError("ANTHROPIC_API_KEY is not set. Add it to your .env file.")
    return Anthropic()

def _call(task, payload):
    for attempt in range(2):
        try:
            r = _client().messages.create(model=MODEL, max_tokens=16000, system=SYSTEM,
                messages=[{"role": "user", "content": task + "\n\n" + payload}])
        except AgentError: raise
        except Exception as e:
            raise AgentError(f"LLM API error: {e}")
        t = re.sub(r"^```(?:json)?|```$", "", r.content[0].text.strip(), flags=re.M).strip()
        try: return json.loads(t)
        except json.JSONDecodeError:
            if attempt: raise AgentError("The model returned an incomplete or invalid analysis. Try again or shorten the PRD.")

def _score(reqs):
    for r in reqs:
        rt = {k: max(0, min(2, int(r.get("ratings", {}).get(k, 0)))) for k in GOOD + ["modifiable"]}
        r["ratings"] = rt
        r["score"] = round(sum(rt[k] for k in GOOD) / 14 * 10, 1)
        zeros = [k for k in GOOD if rt[k] == 0]
        r["status"] = "Fail" if (r["score"] < 5 or zeros) else ("Pass" if r["score"] >= 8 else "Needs Improvement")
    n = max(len(reqs), 1)
    avg = round(sum(r["score"] for r in reqs) / n, 1)
    spec = {k: round(sum(r["ratings"][k] for r in reqs) / (2 * n) * 10, 1) for k in SPEC}
    spec_avg = round(sum(spec.values()) / 4, 1)
    return {"requirements_avg": avg, "specification": spec, "specification_avg": spec_avg,
            "overall": round(0.7 * avg + 0.3 * spec_avg, 1), "total": len(reqs),
            "method": "Each requirement: 7 good-requirement characteristics rated 0 (fails) / 1 (partial) / 2 (meets), sum/14*10. "
                      "Status: Fail if score<5 or any characteristic is 0; Pass if >=8; else Needs Improvement. "
                      "Specification score: mean of correct, unambiguous, traceable, modifiable across requirements, scaled to 10. "
                      "Overall = 0.7 x requirement average + 0.3 x specification average."}

def run(content, name="", description=""):
    ctx = f"Project name: {name or 'n/a'}\nDescription: {description or 'n/a'}\n\nPRD:\n{content[:120000]}"
    # Steps 1-6, 9: read, extract/ID, analyze individually + collectively
    a = _call(f"""Steps 1-6 and 9. Extract every requirement (keep original IDs; assign REQ-001.. if none). Return JSON:
{{"domain":"","summary":"","requirements":[{{"id":"","text":"","section":"",
"ratings":{{"feasible":0,"complete":0,"unambiguous":0,"correct":0,"consistent":0,"traceable":0,"verifiable":0,"modifiable":0}},
"issues":[{{"category":"{CATS}","severity":"critical|major|minor","explanation":"","missing_info":"","related_ids":[],"suggested_correction":"","corrected_text":""}}]}}],
"missing":[{{"title":"","type":"definite|potential","severity":"critical|major|minor","explanation":"","suggested_requirement":""}}],
"questions":[""],"assumptions":[""]}}
Ratings are 0 (fails), 1 (partial), 2 (meets). Cite requirement IDs for inconsistencies.""", ctx)
    reqs = a.get("requirements") or []
    if not reqs: raise AgentError("No requirements could be identified in this document.")
    scores = _score(reqs)
    brief = json.dumps([{"id": r["id"], "text": r["text"], "issues": [i["category"] for i in r["issues"]]} for r in reqs])
    # Step 7: testing engine
    t = _call("""Step 7. For each requirement generate test cases: positive, negative, boundary (where applicable) and edge cases. Return JSON:
{"tests":[{"id":"TC-001","requirement_id":"","type":"positive|negative|boundary|edge","scenario":"","preconditions":"","input":"","expected":"","status":"Ready|Needs clarification|Blocked (missing info)"}]}
Where a threshold is unknown, say so and use status Needs clarification or Blocked. Never report execution results.""", brief)
    # Steps 8, 10: corrected PRD
    p = _call("""Steps 8 and 10. Write the corrected, professionally structured PRD in Markdown (adapt sections: overview, problem, objectives, scope, stakeholders, roles, FR-001.. functional, NFR-001.. non-functional, BR-001.. business rules, constraints, assumptions and dependencies, workflows, acceptance criteria, interfaces, error handling, out of scope, open questions). One behavior per requirement, 'shall' wording, unique IDs, consistent terminology, no invented values (use [TBD - stakeholder to confirm]). Return JSON:
{"prd_markdown":"","traceability":[{"original_id":"","issue":"","corrected_id":"","status":"Resolved|Pending stakeholder clarification"}]}""",
        ctx + "\n\nANALYSIS:\n" + json.dumps({k: a.get(k) for k in ("requirements", "missing", "questions", "assumptions")}))
    # Step 11: second validation pass on corrected PRD
    v = _call("""Step 11. Re-analyze this corrected PRD for NEW or remaining ambiguity, inconsistency, incompleteness, untestable wording or invented values introduced by the corrections. Return JSON:
{"passed":true,"summary":"","new_issues":[{"requirement_id":"","category":"","severity":"","explanation":""}]}""", p.get("prd_markdown", ""))
    # Assemble (flatten issues, link tests to traceability in code)
    issues, n = [], 0
    for r in reqs:
        for i in r.get("issues", []):
            n += 1; issues.append({"id": f"ISS-{n:03d}", "requirement_id": r["id"], "original": r["text"], **i})
    for m in a.get("missing", []):
        n += 1; issues.append({"id": f"ISS-{n:03d}", "requirement_id": "NEW", "original": "(absent from PRD)", "category": "missing",
            "severity": m.get("severity", "major"), "explanation": m.get("explanation", ""), "missing_info": m.get("title", ""),
            "related_ids": [], "suggested_correction": m.get("suggested_requirement", ""), "corrected_text": m.get("suggested_requirement", ""),
            "confirmation": m.get("type", "potential")})
    tests = t.get("tests", [])
    trace = p.get("traceability", [])
    for row in trace:
        row["tests"] = [x["id"] for x in tests if x.get("requirement_id") in (row.get("original_id"), row.get("corrected_id"))]
    return {"project": {"name": name, "domain": a.get("domain", ""), "summary": a.get("summary", "")}, "scores": scores,
            "requirements": reqs, "issues": issues, "questions": a.get("questions", []), "assumptions": a.get("assumptions", []),
            "tests": tests, "prd_markdown": p.get("prd_markdown", ""), "traceability": trace, "validation": v, "disclaimer": DISCLAIMER}
