import asyncio
import os
import re
from typing import Optional, List

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from lean_interact import LocalProject, LeanREPLConfig, LeanServer, Command

app = FastAPI(title="Lean FastAPI Runner (pooled)", version="1.1.0")

# ---- Config ----
POOL_SIZE = int(os.environ.get("LEAN_REPL_POOL_SIZE", "1"))
LEAN_ROOT = os.environ.get("LEAN_PROJECT_ROOT", "")

# ---- REPL pool state ----
_workers: List[LeanServer] = []
_available: asyncio.Queue[int] = asyncio.Queue()
_init_lock = asyncio.Lock()  # guard startup init path


class RunRequest(BaseModel):
    code: str
    env: Optional[int] = 0  # REPL env, as in your example



def remove_lean4_imports(code: str) -> str:
    """
    Strip 'import ...' lines; keep everything else, and drop blank lines left behind.
    """
    import_pattern = re.compile(
        r"^\s*import\s+[a-zA-Z_][a-zA-Z0-9_.]*(?:\s+as\s+[a-zA-Z_][a-zA-Z0-9_]*)?\s*(?:--.*)?$",
        re.MULTILINE,
    )
    code = import_pattern.sub("", code)
    code_lines = code.splitlines()
    cleaned_lines = [line for line in code_lines if line.strip()]
    return "\n".join(cleaned_lines)


async def _init_pool_if_needed():
    """
    Idempotent pool initialization with warm-up so first request isn't slow.
    """
    if _workers:
        return

    async with _init_lock:
        if _workers:
            return


        # Build the workers and warm them up
        project = LocalProject(directory=LEAN_ROOT)
        config = LeanREPLConfig(project=project)
        for i in range(POOL_SIZE):
            server = LeanServer(config)

            # Warm-up: load common imports so later runs are faster
            try:
                _ = server.run(Command(cmd="import Mathlib\nimport Auto\n"))
            except Exception as e:
                # Non-fatal; the worker still exists, but first real call may pay the cost.
                print(f"[warmup worker {i}] non-fatal issue: {e}")

            _workers.append(server)
            _available.put_nowait(i)
        


@app.on_event("startup")
async def startup_event():
    await _init_pool_if_needed()
    print("Workers initialized")


@app.get("/health")
async def health():
    # Report how many workers are currently free
    free = _available.qsize()
    return {"status": "ok", "pool_size": POOL_SIZE, "available_workers": free}


@app.post("/run")
async def run_code(req: RunRequest):
    # Ensure pool is ready (covers cases where startup event didn't fire yet)
    await _init_pool_if_needed()

    if not _workers:
        raise HTTPException(status_code=503, detail="Lean worker pool not initialized")

    # Wait for a free worker; this naturally back-pressures if all 4 are busy
    worker_id = await _available.get()
    try:
        server = _workers[worker_id]
        code = remove_lean4_imports(req.code)
        res = server.run(Command(cmd=code, env=req.env))
        return res
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lean run failed: {e}")
    finally:
        # Always release the worker back to the pool
        _available.put_nowait(worker_id)
