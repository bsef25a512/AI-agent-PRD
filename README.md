# AI PRD Analyzer, Validator, Tester & Generator
Modules: docparser.py (PDF/DOCX/TXT) - agent.py (LLM pipeline, 7 good-requirement + 4 specification scoring, tests, corrected PRD, self-validation) - exporters.py (PDF/DOCX/TXT) - main.py (FastAPI) - static/index.html (dashboard).
## Run
    python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env    # then put your key in ANTHROPIC_API_KEY (backend only, never in frontend)
    uvicorn main:app --reload
Open http://127.0.0.1:8000 and click "Load sample PRD" then "Analyze PRD".
## Scoring
7 good-requirement characteristics (feasible, complete, unambiguous, correct, consistent, traceable, verifiable) rated 0/1/2 by the LLM; scores computed in code. 4 specification characteristics (correct, unambiguous, traceable, modifiable) give the document-level score. Overall = 0.7 x requirement avg + 0.3 x specification avg.
Test cases are AI-generated, never executed against a real system.
