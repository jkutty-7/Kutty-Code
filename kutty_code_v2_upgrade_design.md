# Kutty Code v2 — Upgrade & Feature Design Document

---

## Executive Summary

Kutty Code v1 is a solid terminal-based agentic coding assistant with a clean architecture: a REPL loop, streaming Claude API integration, a tool registry with permission gating, and a basic subagent system. This document redesigns and expands it into **Kutty Code v2** — a production-grade agentic development environment that matches or exceeds the capabilities of tools like Claude Code, Cursor Agent, and Cline, while staying true to its terminal-first, lightweight philosophy.

The upgrades span seven major areas: **context intelligence**, **tool ecosystem expansion**, **advanced agent orchestration**, **developer workflow integration**, **session & memory persistence**, **UI/UX evolution**, and **extensibility architecture**.

---

## 1. Context Intelligence Engine

### 1.1 Codebase Indexing & Semantic Search

**Problem:** Currently, Kutty Code relies on `grep_search` and `glob_search` — raw text matching with no understanding of code structure.

**Upgrade:**
- **AST-aware indexing** — On first launch in a project, build a lightweight index of files, symbols (functions, classes, imports), and their relationships. Use `tree-sitter` bindings for multi-language parsing.
- **Semantic search tool** (`search_codebase`) — Instead of raw grep, let Claude search by intent: *"find where user authentication is handled"* resolves to relevant files even if the word "auth" isn't in them.
- **Dependency graph** — Build an import/require graph so Claude understands how files relate. When editing `utils/auth.py`, automatically surface its callers and dependents.
- **Incremental re-indexing** — Watch for file changes (via `watchdog` or `inotify`) and update the index incrementally, not from scratch.

**New tools:**
| Tool | Permission | Description |
|------|-----------|-------------|
| `search_codebase` | SAFE | Semantic + keyword hybrid search across indexed codebase |
| `get_symbol_info` | SAFE | Get definition, references, and type info for a symbol |
| `get_dependency_graph` | SAFE | Show import/dependency relationships for a file or module |

### 1.2 KUTTY.md Project Context File

**Inspiration:** Claude Code's `CLAUDE.md` system.

- On entering a project directory, Kutty auto-reads `.kutty/context.md` (if it exists) for coding standards, architecture notes, preferred libraries, and review checklists.
- Support hierarchy: global (`~/.kutty/context.md`) → project root (`.kutty/context.md`) → subdirectory overrides.
- **Auto-learning:** After sessions, Kutty can append discovered facts (build commands, test frameworks, quirks) to the project context file with user approval.

### 1.3 Smart Context Window Management

**Problem:** Long sessions fill the context window, degrading performance.

**Upgrade:**
- **Token budget tracking** — Display remaining context capacity in the prompt or on demand.
- **Automatic compaction** — When approaching 80% of the context window, offer to compact: summarize earlier conversation turns while preserving tool outputs and decisions.
- **Sliding window with anchors** — Keep the system prompt, project context, and the last N turns always in context. Older turns get summarized into a "session memory" block.
- **Large file handling** — When reading files over 500 lines, automatically chunk and only load relevant sections based on the current task.

---

## 2. Expanded Tool Ecosystem

### 2.1 Git Integration Tools

The current system requires Claude to use raw `bash` for git operations. Dedicated tools provide safety, better UX, and structured output.

| Tool | Permission | Description |
|------|-----------|-------------|
| `git_status` | SAFE | Structured view of repo state (branch, staged, unstaged, untracked) |
| `git_diff` | SAFE | Show diff for staged/unstaged/specific files with context |
| `git_log` | SAFE | Browseable commit history with filters |
| `git_commit` | ASK | Stage and commit with a message |
| `git_branch` | ASK | Create, switch, or delete branches |
| `git_stash` | ASK | Stash/unstash working changes |

### 2.2 Test Runner Tool

| Tool | Permission | Description |
|------|-----------|-------------|
| `run_tests` | ASK | Auto-detect test framework (pytest, jest, go test, cargo test), run tests, parse results into structured pass/fail/error output |

**Key behavior:** On test failure, the tool returns structured error info (file, line, assertion, stack trace) so Claude can immediately act on failures without parsing raw terminal output.

### 2.3 LSP Integration Tool

| Tool | Permission | Description |
|------|-----------|-------------|
| `lsp_diagnostics` | SAFE | Get current errors/warnings from the language server |
| `lsp_hover` | SAFE | Get type information and documentation for a symbol at a position |
| `lsp_references` | SAFE | Find all references to a symbol across the codebase |
| `lsp_rename` | ASK | Rename a symbol across the entire project safely |

### 2.4 Web & Documentation Tools

| Tool | Permission | Description |
|------|-----------|-------------|
| `web_search` | SAFE | Search the web for documentation, error messages, or solutions |
| `fetch_url` | SAFE | Fetch and extract readable content from a URL |
| `read_docs` | SAFE | Query project documentation (README, docs/, wiki) with smart extraction |

### 2.5 Multi-File Edit Tool

**Problem:** The current `edit_file` does single search-and-replace. Complex refactors require many sequential calls.

**Upgrade:**
| Tool | Permission | Description |
|------|-----------|-------------|
| `multi_edit` | ASK | Apply a batch of coordinated edits across multiple files atomically. Validates all edits before applying any. Supports rollback on failure. |

**Format:**
```json
{
  "edits": [
    {"file": "src/auth.py", "old": "...", "new": "..."},
    {"file": "src/routes.py", "old": "...", "new": "..."},
    {"file": "tests/test_auth.py", "old": "...", "new": "..."}
  ]
}
```

### 2.6 Notebook Tool

| Tool | Permission | Description |
|------|-----------|-------------|
| `notebook_edit` | ASK | Read/write/execute Jupyter notebook cells — for data science workflows |

---

## 3. Advanced Agent Orchestration

### 3.1 Parallel Subagents (Async)

**Problem:** Current subagents are synchronous — the main loop blocks until they complete.

**Upgrade:**
- **Async subagent spawning** — Fire off exploration or test-running subagents in the background. The main agent continues working and receives results when ready.
- **Subagent pool** — Up to 5 concurrent subagents, each with isolated context windows.
- **Progress callbacks** — Subagents report progress that surfaces in the UI as status indicators.

### 3.2 Specialized Agent Types

Expand beyond explore/plan/general:

| Agent Type | Tools Available | Purpose |
|------------|----------------|---------|
| `explore` | read, search, glob, get_symbol_info | Read-only codebase exploration |
| `plan` | read, search, glob, get_symbol_info | Architecture planning with structured output |
| `implement` | all tools | Full implementation with write access |
| `test` | read, run_tests, bash (restricted) | Run tests, analyze failures, suggest fixes |
| `review` | read, search, git_diff, lsp_diagnostics | Code review with structured feedback |
| `debug` | read, bash, lsp_diagnostics, run_tests | Interactive debugging with breakpoint awareness |
| `refactor` | read, search, multi_edit, run_tests | Safe multi-file refactoring with test verification |

### 3.3 Agent Worktrees (Isolation)

**Inspiration:** Claude Code's `isolation: worktree` feature.

- For destructive operations (large refactors, experimental changes), spawn agents in isolated git worktrees.
- Changes are made in the worktree, tested there, and only merged back to the main branch on explicit approval.
- Prevents "oops, the agent broke everything" scenarios.

### 3.4 Agent Chaining & Pipelines

Allow defining multi-step workflows:

```yaml
# .kutty/workflows/feature.yaml
name: implement-feature
steps:
  - agent: plan
    prompt: "Analyze the codebase and create an implementation plan for: {task}"
    output: plan
  - agent: implement
    prompt: "Implement the following plan:\n{plan}"
    output: changes
  - agent: test
    prompt: "Run all tests and fix any failures from the recent changes"
    output: test_results
  - agent: review
    prompt: "Review the changes made and suggest improvements"
    output: review
```

---

## 4. Developer Workflow Integration

### 4.1 Hooks System

**Inspiration:** Claude Code's hooks.

Run shell commands automatically before or after Kutty actions:

```yaml
# .kutty/hooks.yaml
hooks:
  after_file_write:
    - command: "black {file}"          # Auto-format Python
      match: "*.py"
    - command: "prettier --write {file}" # Auto-format JS/TS
      match: "*.{js,ts,jsx,tsx}"
  
  before_commit:
    - command: "npm run lint"
    - command: "npm test"
  
  after_edit:
    - command: "eslint --fix {file}"
      match: "*.{js,ts}"
```

### 4.2 Custom Slash Commands

Let users define reusable commands:

```markdown
<!-- .kutty/commands/review-pr.md -->
Review the current git diff against main branch.
Check for: security issues, performance problems, 
missing tests, and style violations.
Output a structured review with severity levels.
```

Usage: `/review-pr` in the REPL.

Support parameterized commands:
```markdown
<!-- .kutty/commands/fix-issue.md -->
Fix GitHub issue #$ARGUMENTS following our coding standards.
Read the issue, understand the problem, implement the fix,
and run relevant tests.
```

Usage: `/fix-issue 42`

### 4.3 MCP (Model Context Protocol) Support

**This is the highest-impact extensibility feature.**

Implement MCP client support so Kutty Code can connect to any MCP server:

```yaml
# .kutty/mcp.yaml
servers:
  - name: github
    url: "https://github.mcp.example.com/sse"
  - name: jira
    command: "npx @modelcontextprotocol/server-jira"
    env:
      JIRA_URL: "https://team.atlassian.net"
  - name: postgres
    command: "npx @modelcontextprotocol/server-postgres"
    env:
      DATABASE_URL: "postgresql://..."
```

This unlocks 300+ integrations without writing custom tool code: GitHub PRs, Slack messages, database queries, Sentry errors, and more.

### 4.4 Plan Mode

**Problem:** Sometimes you want Claude to think before acting.

**Upgrade:**
- `/plan` toggle — When enabled, Claude proposes a structured plan before executing any write operations.
- After plan approval, the user chooses:
  - **"Go, auto-approve edits"** — Execute the plan without per-edit confirmation
  - **"Go, I'll review each edit"** — Step through changes one by one
  - **"Revise"** — Ask Claude to modify the plan
- Plan mode blocks all write tools until explicit approval.

### 4.5 Watch Mode

**New command:** `/watch <pattern> <instruction>`

```
/watch "src/**/*.test.ts" "Run the changed test file and fix any failures"
```

Kutty watches for file changes matching the pattern and automatically triggers the instruction. Useful for TDD loops, hot-reload debugging, and continuous integration workflows.

---

## 5. Session & Memory System

### 5.1 Enhanced Session Management

**Current:** Basic JSON save/load with timestamp IDs.

**Upgrade:**
- **Named sessions** — `/save api-refactor` instead of auto-generated IDs.
- **Session metadata** — Track: files modified, tools used, tokens consumed, duration, git branch.
- **Session branching** — Fork a session to explore an alternative approach without losing the original.
- **Session search** — `/sessions search "authentication bug"` to find relevant past sessions.
- **Auto-resume** — On launch in a project directory, offer to resume the most recent session for that project.

### 5.2 Persistent Memory (Cross-Session)

**Problem:** Every new session starts from zero. Claude rediscovers the same facts about your codebase every time.

**Upgrade:**
- **Project memory store** (`.kutty/memory.json`) — Automatically accumulated facts:
  - Build commands and test commands
  - Architecture patterns discovered
  - Common error resolutions
  - User preferences for this project
- **Memory retrieval** — At session start, relevant memories are injected into the system prompt.
- **User-managed** — `/memory list`, `/memory forget <id>`, `/memory add "always use pnpm, not npm"`.

### 5.3 Conversation Checkpointing

**Current:** Single checkpoint per turn (for error recovery).

**Upgrade:**
- **Named checkpoints** — `/checkpoint before-refactor` to save state at meaningful points.
- **Checkpoint diff** — Show what changed since a checkpoint.
- **Rollback** — `/rollback before-refactor` to restore both conversation state and file system state (via git).

---

## 6. Terminal UI/UX Evolution

### 6.1 Rich Terminal Output (using `rich`)

- **Contextual spinners** — Show what the agent is doing during long operations with descriptive text: `"Reading 12 files..."`, `"Running pytest..."`, `"Indexing codebase..."`.
- **Inline diff view** — Before applying edits, render a colored unified diff in the terminal (green/red like `git diff`) for user review. Use `rich.syntax` for highlighting.
- **Tree view** — `/tree` renders the project structure with `rich.tree`, marking recently modified files with a `*` and highlighting files in the current task context.
- **Token usage bar** — A compact status bar showing input/output tokens, estimated cost, and context window utilization percentage. Updated after each turn.
- **Streaming syntax highlighting** — During streaming, detect fenced code blocks and apply `rich.syntax` highlighting in real-time as tokens arrive.
- **Collapsible tool output** — Long tool results (file reads, test output >50 lines) are truncated by default with `[+] Show full output` that expands on keypress.
- **Colored panels for tool execution** — Each tool call gets a bordered `rich.panel` showing the tool name, arguments, and result summary.

### 6.2 Terminal Notifications

- **Bell character (`\a`)** — Ring the terminal bell on task completion or when user input is needed (works with any terminal emulator's notification system).
- **tmux/screen integration** — Set the tmux window name to reflect current status (`kutty: running tests`, `kutty: awaiting input`).
- **Webhook support** — Optional: post to a Slack/Discord webhook when long-running tasks complete. Configured via `.kutty/config.yaml`.

### 6.3 Input Enhancements (prompt_toolkit)

- **Multi-line input** — `Shift+Enter` or `\` for continuation lines. Detect and handle pasted multi-line text.
- **File reference syntax** — `@filename` injects file contents into the message: `"Fix the bug in @src/auth.py based on this error: ..."`. Supports glob: `@src/utils/*.py`.
- **Tab completion** — Auto-complete file paths, slash commands, custom commands, and tool names using `prompt_toolkit` completers.
- **Vim/Emacs keybindings** — Configurable via `KUTTY_KEYBINDINGS=vi` or `KUTTY_KEYBINDINGS=emacs` (prompt_toolkit supports both natively).
- **Pipe input** — Support piping stdin: `echo "explain this error" | kutty` or `cat error.log | kutty "fix this"` for scriptable usage.
- **Reverse history search** — `Ctrl+R` to search through command history (prompt_toolkit built-in).

### 6.4 Terminal Dashboard (`/stats`)

- **Session stats** — Token count, tool calls, files modified, duration, estimated cost for the current session.
- **Usage history** — Daily/weekly usage rendered as a simple ASCII bar chart.
- **Model breakdown** — Which models were used (main vs subagent) and token distribution across them.

---

## 7. Extensibility & Configuration Architecture

### 7.1 Plugin System

Allow third-party tools and extensions:

```python
# ~/.kutty/plugins/my_tool.py
from kutty.tools import BaseTool, PermissionLevel

class MyCustomTool(BaseTool):
    name = "deploy_staging"
    description = "Deploy the current branch to staging"
    permission_level = PermissionLevel.DANGEROUS
    input_schema = {...}
    
    async def execute(self, **kwargs) -> str:
        # Custom deployment logic
        ...
```

**Plugin discovery:** Kutty scans `~/.kutty/plugins/` and `.kutty/plugins/` for tool definitions and auto-registers them.

### 7.2 Multi-Model Support

**Current:** Locked to Anthropic Claude.

**Upgrade:**
- **Provider abstraction layer** — Support multiple LLM backends behind a common interface:
  - Anthropic Claude (primary)
  - OpenAI GPT-4 / o-series
  - Google Gemini
  - Local models via Ollama
  - OpenRouter for unified access
- **Model routing** — Use cheaper/faster models for subagent exploration and the best model for main reasoning:
  ```yaml
  # .kutty/config.yaml
  models:
    main: claude-sonnet-4-20250514
    subagent_explore: claude-haiku  # Fast and cheap
    subagent_implement: claude-sonnet-4-20250514  # Balanced
  ```
- **Fallback chain** — If the primary model is rate-limited, automatically fall back to alternatives.

### 7.3 Configuration Hierarchy

```
Defaults (built-in)
  ↓ overridden by
Global (~/.kutty/config.yaml)
  ↓ overridden by
Project (.kutty/config.yaml)
  ↓ overridden by
Environment variables (KUTTY_*)
  ↓ overridden by
CLI flags (--model, --max-tokens, etc.)
```

### 7.4 Permission Profiles

Pre-defined permission sets for different use cases:

```yaml
profiles:
  safe:        # Read-only exploration
    write_file: deny
    edit_file: deny
    bash: deny
    multi_edit: deny
    
  supervised:  # Default — ask for writes
    write_file: ask
    edit_file: ask
    bash: ask
    
  autonomous:  # YOLO mode — auto-approve everything
    write_file: allow
    edit_file: allow
    bash: allow
    
  ci:          # For CI/CD pipelines
    write_file: allow
    edit_file: allow
    bash: allow
    git_commit: allow
```

Usage: `kutty --profile autonomous` or `/profile safe`

---

## 8. Upgraded System Prompt Design

The v2 system prompt should be restructured to support all new capabilities:

```
IDENTITY & CONTEXT
├── Name, version, working directory, platform, datetime
├── Project context from .kutty/context.md hierarchy
├── Project memory (accumulated facts from past sessions)
└── Active permission profile

CAPABILITIES MANIFEST
├── Tool registry (with descriptions, organized by category)
├── Available subagent types and when to use each
├── MCP servers connected and their capabilities
└── Custom commands available

BEHAVIORAL GUIDELINES
├── Planning: Always think before multi-file changes
├── Safety: Prefer reversible operations, use git
├── Communication: Explain what you're doing and why
├── Error handling: On failure, diagnose before retrying
├── Context management: Be token-efficient, use subagents for exploration
└── Testing: Run tests after changes, fix failures before reporting success

TOOL USAGE RULES
├── Permission awareness (current profile)
├── Tool selection heuristics (when to use which tool)
├── Bash safety rules (never rm -rf /, confirm destructive commands)
├── Git workflow (branch before risky changes, commit atomically)
└── Multi-edit coordination (validate all edits before applying)

OUTPUT FORMAT
├── Code changes: show diffs or explain what changed
├── Plans: structured with steps, risks, and alternatives
├── Errors: include diagnosis and suggested fix
└── Progress: report what was done and what remains
```

---

## 9. New Architecture Diagram

```
User input (terminal / @file references / piped stdin)
│
▼
InputHandler ← prompt_toolkit: history, multi-line, tab-complete, @file refs, vim/emacs mode
│
▼
KuttyApp ← REPL loop, slash commands, custom commands, hooks, watch mode
│
├── ConfigManager ← hierarchical config (defaults → global → project → env → CLI)
├── ProjectContext ← .kutty/context.md hierarchy + auto-learned facts
├── MemoryStore ← persistent cross-session memory
├── SessionManager ← named sessions, branching, search, auto-resume
│
▼
AgentLoop ← THE CORE: streams LLM API, executes tools, manages context budget
│
├── ContextManager ← token tracking, auto-compaction, sliding window
├── PlanMode ← structured planning before execution
│
┌───┴──────────────────────────────────────────────────┐
│                                                       │
▼                                                       ▼
ToolRegistry                                    PermissionManager
│                                               (profiles: safe/supervised/
│                                                autonomous/ci)
├── CODEBASE INTELLIGENCE
│   ├── search_codebase (SAFE)    — semantic + keyword search
│   ├── get_symbol_info (SAFE)    — AST-aware symbol lookup
│   └── get_dependency_graph (SAFE) — import/require graph
│
├── FILE OPERATIONS
│   ├── read_file (SAFE)          — with line numbers, chunking
│   ├── write_file (ASK)          — create/overwrite
│   ├── edit_file (ASK)           — search-and-replace
│   └── multi_edit (ASK)          — atomic multi-file edits
│
├── SEARCH
│   ├── grep_search (SAFE)        — regex across files
│   └── glob_search (SAFE)        — find files by pattern
│
├── GIT
│   ├── git_status (SAFE)         — structured repo state
│   ├── git_diff (SAFE)           — colored diff output
│   ├── git_log (SAFE)            — filterable commit history
│   ├── git_commit (ASK)          — stage + commit
│   ├── git_branch (ASK)          — branch management
│   └── git_stash (ASK)           — stash operations
│
├── EXECUTION
│   ├── bash (DANGEROUS)          — shell commands
│   ├── run_tests (ASK)           — auto-detect framework, structured output
│   └── notebook_edit (ASK)       — Jupyter cell operations
│
├── LANGUAGE INTELLIGENCE
│   ├── lsp_diagnostics (SAFE)    — errors/warnings
│   ├── lsp_hover (SAFE)          — type info + docs
│   ├── lsp_references (SAFE)     — find all references
│   └── lsp_rename (ASK)          — project-wide rename
│
├── WEB & DOCS
│   ├── web_search (SAFE)         — search the web
│   ├── fetch_url (SAFE)          — readable URL content
│   └── read_docs (SAFE)          — project documentation
│
├── MCP TOOLS (dynamic, from connected servers)
│   └── [registered at runtime from .kutty/mcp.yaml]
│
├── PLUGINS (user-defined, from .kutty/plugins/)
│   └── [discovered and registered at startup]
│
└── spawn_subagent (SAFE) ──────► SubagentManager
                                  │
                                  ├── Async execution (up to 5 parallel)
                                  ├── Worktree isolation (optional)
                                  │
                                  ├── explore   → read-only, semantic search
                                  ├── plan      → architecture planning
                                  ├── implement → full write access
                                  ├── test      → run tests, diagnose failures
                                  ├── review    → code review, linting
                                  ├── debug     → interactive debugging
                                  └── refactor  → multi-file changes + verification

HOOKS ENGINE
├── after_file_write → auto-format (black, prettier)
├── before_commit → lint, test
├── after_edit → eslint --fix
└── [user-defined in .kutty/hooks.yaml]

LLM PROVIDER LAYER
├── AnthropicProvider (primary)
├── OpenAIProvider
├── GeminiProvider
├── OllamaProvider (local)
├── OpenRouterProvider (unified)
└── Model routing (main vs subagent tiers)
```

---

## 10. Implementation Priority

### Phase 1 — Foundation (Weeks 1–3)
1. Configuration hierarchy system
2. `.kutty/context.md` project context
3. Git integration tools (status, diff, log, commit)
4. Smart context window management (token tracking + compaction)
5. Named sessions and session search

### Phase 2 — Intelligence (Weeks 4–6)
6. Codebase indexing with tree-sitter
7. Semantic search tool
8. Test runner tool with structured output
9. Multi-file edit tool
10. Persistent memory system

### Phase 3 — Orchestration (Weeks 7–9)
11. Async parallel subagents
12. Expanded agent types (test, review, debug, refactor)
13. Plan mode
14. Hooks system
15. Custom slash commands

### Phase 4 — Ecosystem (Weeks 10–12)
16. MCP client support
17. Multi-model provider layer
18. Plugin system
19. Web search & URL fetch tools
20. Permission profiles

### Phase 5 — Polish (Weeks 13–14)
21. Inline terminal diff view with `rich`
22. Token usage bar and `/stats` dashboard
23. Watch mode
24. Terminal notifications (bell, tmux, webhooks)
25. Agent worktree isolation

---

## 11. File Structure (v2)

```
kutty/
├── main.py
├── kutty/
│   ├── app.py                    # KuttyApp — REPL, commands, hooks
│   ├── config/
│   │   ├── manager.py            # Hierarchical config resolution
│   │   ├── profiles.py           # Permission profiles
│   │   └── defaults.yaml         # Built-in defaults
│   │
│   ├── agent/
│   │   ├── loop.py               # AgentLoop — streaming, checkpoints
│   │   ├── context.py            # ContextManager — token budget, compaction
│   │   ├── planner.py            # PlanMode — structured planning
│   │   ├── subagent.py           # SubagentManager — async, parallel
│   │   ├── prompts.py            # System prompts for all agent types
│   │   └── router.py             # Agent type selection heuristics
│   │
│   ├── tools/
│   │   ├── base.py               # BaseTool ABC
│   │   ├── registry.py           # ToolRegistry — discovery, schema gen
│   │   ├── codebase/
│   │   │   ├── search.py         # search_codebase (semantic)
│   │   │   ├── symbols.py        # get_symbol_info (AST)
│   │   │   └── deps.py           # get_dependency_graph
│   │   ├── files/
│   │   │   ├── read.py           # read_file
│   │   │   ├── write.py          # write_file
│   │   │   ├── edit.py           # edit_file
│   │   │   └── multi_edit.py     # multi_edit (atomic batch)
│   │   ├── search/
│   │   │   ├── grep.py           # grep_search
│   │   │   └── glob.py           # glob_search
│   │   ├── git/
│   │   │   ├── status.py         # git_status
│   │   │   ├── diff.py           # git_diff
│   │   │   ├── log.py            # git_log
│   │   │   ├── commit.py         # git_commit
│   │   │   ├── branch.py         # git_branch
│   │   │   └── stash.py          # git_stash
│   │   ├── execution/
│   │   │   ├── bash.py           # bash
│   │   │   ├── tests.py          # run_tests
│   │   │   └── notebook.py       # notebook_edit
│   │   ├── lsp/
│   │   │   ├── client.py         # LSP client connection
│   │   │   ├── diagnostics.py    # lsp_diagnostics
│   │   │   ├── hover.py          # lsp_hover
│   │   │   ├── references.py     # lsp_references
│   │   │   └── rename.py         # lsp_rename
│   │   ├── web/
│   │   │   ├── search.py         # web_search
│   │   │   ├── fetch.py          # fetch_url
│   │   │   └── docs.py           # read_docs
│   │   └── mcp/
│   │       ├── client.py         # MCP protocol client
│   │       └── registry.py       # Dynamic tool registration from MCP
│   │
│   ├── permissions/
│   │   ├── manager.py            # PermissionManager
│   │   └── profiles.py           # Profile definitions
│   │
│   ├── index/
│   │   ├── indexer.py            # Codebase indexer (tree-sitter)
│   │   ├── store.py              # Index storage and queries
│   │   └── watcher.py            # File change watcher
│   │
│   ├── memory/
│   │   ├── store.py              # Persistent memory (cross-session)
│   │   └── retriever.py          # Relevant memory injection
│   │
│   ├── session/
│   │   ├── manager.py            # Named sessions, branching, search
│   │   └── checkpoint.py         # Named checkpoints with file state
│   │
│   ├── hooks/
│   │   ├── engine.py             # Hook execution engine
│   │   └── loader.py             # Parse .kutty/hooks.yaml
│   │
│   ├── commands/
│   │   ├── loader.py             # Custom command discovery
│   │   └── builtin.py            # Built-in slash commands
│   │
│   ├── providers/
│   │   ├── base.py               # LLMProvider ABC
│   │   ├── anthropic.py          # Claude API
│   │   ├── openai.py             # GPT / o-series
│   │   ├── gemini.py             # Google Gemini
│   │   ├── ollama.py             # Local models
│   │   ├── openrouter.py         # OpenRouter
│   │   └── router.py             # Model routing logic
│   │
│   ├── plugins/
│   │   └── loader.py             # Plugin discovery and registration
│   │
│   ├── ui/
│   │   ├── terminal.py           # Rich terminal output (diffs, panels, spinners)
│   │   ├── input.py              # InputHandler (multi-line, tab-complete, @file refs, vim mode)
│   │   ├── notifications.py      # Terminal bell, tmux status, webhooks
│   │   └── stats.py              # /stats dashboard (tokens, cost, usage history)
│   │
│   └── context/
│       ├── project.py            # .kutty/context.md reader
│       └── hierarchy.py          # Context merging (global → project → sub)
│
├── .kutty/                       # Project-level config (in user's repo)
│   ├── config.yaml
│   ├── context.md
│   ├── hooks.yaml
│   ├── mcp.yaml
│   ├── memory.json
│   ├── commands/
│   │   ├── review-pr.md
│   │   └── fix-issue.md
│   └── plugins/
│       └── deploy.py
│
└── sessions/                     # Session storage
    └── api-refactor_20250303.json
```

---

## Summary of All New Features

| # | Feature | Category | Impact |
|---|---------|----------|--------|
| 1 | Codebase indexing + semantic search | Context Intelligence | High |
| 2 | Project context file (.kutty/context.md) | Context Intelligence | High |
| 3 | Auto context compaction | Context Intelligence | High |
| 4 | Git integration tools (6 tools) | Tool Ecosystem | High |
| 5 | Test runner with structured output | Tool Ecosystem | High |
| 6 | Multi-file atomic edits | Tool Ecosystem | High |
| 7 | LSP integration (4 tools) | Tool Ecosystem | Medium |
| 8 | Web search + URL fetch | Tool Ecosystem | Medium |
| 9 | Notebook support | Tool Ecosystem | Low |
| 10 | Async parallel subagents | Agent Orchestration | High |
| 11 | Expanded agent types (7 types) | Agent Orchestration | High |
| 12 | Agent worktree isolation | Agent Orchestration | Medium |
| 13 | Agent pipelines (YAML workflows) | Agent Orchestration | Medium |
| 14 | Hooks system | Workflow Integration | High |
| 15 | Custom slash commands | Workflow Integration | Medium |
| 16 | MCP protocol support | Workflow Integration | Very High |
| 17 | Plan mode | Workflow Integration | High |
| 18 | Watch mode | Workflow Integration | Medium |
| 19 | Named sessions + search | Session & Memory | Medium |
| 20 | Persistent cross-session memory | Session & Memory | High |
| 21 | Named checkpoints with rollback | Session & Memory | Medium |
| 22 | Inline terminal diff view | Terminal UI | Medium |
| 23 | Token usage bar + /stats dashboard | Terminal UI | Medium |
| 24 | Multi-line input + @file references + pipe support | Terminal UI | High |
| 25 | Multi-model provider support | Extensibility | High |
| 26 | Plugin system | Extensibility | Medium |
| 27 | Permission profiles | Extensibility | Medium |
| 28 | Configuration hierarchy | Extensibility | High |

**Total: 28 new features, expanding tools from 7 to 25+, agent types from 3 to 7, and adding 5 entirely new subsystems (indexing, hooks, MCP, memory, plugins).**
