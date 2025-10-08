# ---------- Base: Python ----------
    FROM python:3.11-slim

    # We’ll install: elan (Lean toolchain), lake (via elan), git (for deps), cvc5, z3
    ENV DEBIAN_FRONTEND=noninteractive
    RUN apt-get update && apt-get install -y --no-install-recommends \
          curl ca-certificates xz-utils git bash coreutils time z3 cvc5 \
        && rm -rf /var/lib/apt/lists/*
    
    # ---------- Install elan (Lean toolchain manager) ----------
    ENV ELAN_HOME=/root/.elan
    ENV PATH="/root/.elan/bin:${PATH}"
    # Install elan without prompting; don’t pick a default toolchain now
    RUN curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh \
        | bash -s -- -y --default-toolchain none
    
    # ---------- App workspace ----------
    WORKDIR /srv/app
    
    # Copy Lean pins first to leverage Docker layer cache when your server.py changes
    COPY lakefile.lean ./lakefile.lean
    COPY lean-toolchain ./lean-toolchain
    COPY lake-manifest.json ./lake-manifest.json

    
    # Bootstrap the exact toolchain pinned in lean-toolchain &
    # fetch dependencies (Mathlib + Auto). The first lake call triggers elan bootstrap.
    RUN lake --version >/dev/null 2>&1 || true
    RUN lake update
    
    # Optional warm build to speed up first REPL requests; allow partial success
    RUN lake build || true
    
    # ---------- Python deps ----------
    # python:3.11-slim allows system-wide pip installs (PEP 668 not enforced here),
    # but you can use a venv if you prefer.
    COPY requirements.txt ./requirements.txt
    RUN pip install --no-cache-dir -r requirements.txt
    
    # ---------- Your FastAPI server ----------
    COPY server.py ./server.py
    
    # ---------- Runtime env ----------
    ENV PORT=8080
    ENV LEAN_PROJECT_ROOT=/srv/app
    
    EXPOSE 8080
    CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
    