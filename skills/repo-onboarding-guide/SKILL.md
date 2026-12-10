---
name: repo-onboarding-guide
version: 1.0.0
description: >-
  Zero-mutation reconnaissance and plain-language onboarding guide for an
  unfamiliar GitHub repository, archive (.zip/.tar.gz), or handed-off codebase.
  Use this skill whenever the user hands over an unknown repo or package and
  asks what it does, whether their machine can run it, how to get it running
  quickly, or where to start modifying it. Checks real hardware/OS/runtime
  prerequisites BEFORE installing dependencies and produces a concise
  architecture map, minimal runnable steps, and modification entry points. Skip
  for repos the user already knows well or direct bug-fix tasks.
---

# Repo Onboarding Guide (10-Minute Codebase Walkthrough)

When a user drops an unfamiliar open-source repository or `.zip`/`.tar.gz`
delivery bundle into the workspace, **never** blindly dump translated README
fluff and **never** start installing heavy packages (`pip`/`npm`/`conda`) before
checking whether the machine can actually run the project.

## Core Guardrails

1. **Read-only first**: inspect structure, manifests, entry points, and system
   requirements before modifying the environment or installing dependencies.
2. **Check reality against the user's machine**: verify actual OS, CPU/RAM,
   GPU/VRAM (for ML/vision/3D projects), installed runtimes (Python/Node/JDK/Go),
   and required external API keys or services upfront.
3. **Skip noise directories**: never recursively crawl `node_modules/`, `.git/`,
   `dist/`, `build/`, `.venv/`, or large binary asset folders.

## Step-by-Step Inspection Flow

### Step 1: Safe Unpack & Bounded Tree Scan
- If given an archive (`.zip`, `.tar.gz`), inspect top-level contents first
  (avoid zip-bombing the current directory; extract into a dedicated sibling
  folder if no single root directory exists).
- List top 2–3 directory levels plus key manifest files (`README*`,
  `package.json`, `pyproject.toml`, `requirements.txt`, `Cargo.toml`, `go.mod`,
  `Dockerfile`, `docker-compose*.yml`, `.env.example`, `Makefile`).

### Step 2: Architecture & Entry-Point Reading
Read only the high-leverage files (typically 3–6 files):
- README / docs (for claimed scope)
- Dependency manifest & scripts (for real runtime stack and build/run commands)
- Primary entry point (`main.py`, `app.py`, `src/index.*`, `server.*`,
  `AndroidManifest.xml`, etc.)
- Sample config (`.env.example`, `config.example.*`)

Cross-check what the **actual code** does vs. what the README claims (flag
dead scripts, hardcoded paths, or outdated instructions).

### Step 3: Local Feasibility & Risk Pre-Check
Compare project requirements against the local machine:
- **Runtime versions**: e.g., requires Python 3.10–3.11 (breaks on 3.13), Node
  20+, specific CUDA version, or Linux-only shell commands on Windows.
- **Hardware limits**: e.g., local LLM/diffusion weights requiring 12–24 GB VRAM
  when the host only has 4–8 GB VRAM—call this out immediately with realistic
  alternatives (quantized model, CPU fallback, or cloud API).
- **External prerequisites**: API keys, database services, Docker daemon,
  browser drivers, or paid endpoints.

## Deliverable Format (Concise & Plain-Language)

Present a scannable onboarding card in 5 short sections:

1. **One-Sentence Identity**: what this project actually does and who it is for.
2. **Can Your Machine Run It? (Feasibility Verdict)**: `Ready` / `Needs Setup` /
   `Hardware or OS Blocker`, listing exact blockers or caveats up front.
3. **Core Architecture & Data Flow**: 3–5 bullet flow (or compact ASCII/Mermaid
   diagram) showing how input becomes output.
4. **Minimal First-Run Commands**: exact copy-paste commands for the user's
   actual OS/shell to reach the first working result (using isolated venv/local
   install rather than polluting global system packages).
5. **Secondary-Development Map**: a compact table of the 4–8 key files the user
   actually needs to know:
   `| Want to Change... | Look Here | Notes |`

End by asking whether the user wants you to proceed with setting up the isolated
environment and running the minimal demo.
