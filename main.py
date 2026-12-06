from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import Response, FileResponse
from fastapi.staticfiles import StaticFiles
import docparser, agent, exporters

app = FastAPI(title="AI PRD Analyzer")

@app.post("/api/analyze")
def analyze(file: UploadFile = File(None), text: str = Form(""), name: str = Form(""), description: str = Form("")):
    try:
        content = docparser.extract(file.filename, file.file.read()) if file and file.filename else text
        if len(content.strip()) < 50: raise ValueError("The document is empty or too short to analyze.")
        return agent.run(content, name, description)
    except ValueError as e: raise HTTPException(400, str(e))
    except agent.AgentError as e: raise HTTPException(502, str(e))

@app.get("/api/sample")
def sample(): return Response(open("sample_prd.txt", encoding="utf-8").read(), media_type="text/plain")

@app.post("/api/download")
def download(payload: dict):
    kind, fmt = payload.get("kind"), payload.get("fmt")
    if kind not in ("report", "prd", "tests", "trace") or fmt not in ("pdf", "docx", "txt"): raise HTTPException(400, "Invalid download request")
    data, mime = exporters.build(kind, fmt, payload["result"])
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{kind}.{fmt}"'})

@app.get("/")
def index(): return FileResponse("static/index.html")
app.mount("/static", StaticFiles(directory="static"), name="static")
