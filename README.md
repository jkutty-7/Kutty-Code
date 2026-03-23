# Kutty Code v2

A terminal-based agentic coding assistant powered by Claude. Built from scratch in pure Python — no frameworks, no wrappers, just a clean architecture that gives you full control.

```
kutty> explain how authentication works in this codebase
kutty> refactor the database layer to use async/await
kutty> fix the failing tests in src/api/
kutty> @src/auth.py what's wrong with this function?
```

---

## Features

### Core
- **Streaming Claude API** — real-time token streaming with Rich terminal output
- **Tool-use loop** — Claude calls tools, sees results, iterates until done
- **20+ built-in tools** — file ops, git, search, web, tests, shell, agents
- **Permission gating** — safe / supervised / autonomous / CI profiles

### Context Intelligence
- **AST-aware codebase indexing** — Python (ast) + JS/TS (regex) symbol extraction
- **`search_codebase`** — keyword + symbol search across indexed project
- **`get_dependency_graph`** — import/require relationship map for any file
- **Project context** — auto-reads `.kutty/context.md` on every session
- **Smart compaction** — auto-summarises old turns when context fills up

### Agent Orchestration
- **7 subagent types** — `explore`, `plan`, `implement`, `test`, `review`, `debug`, `refactor`
- **Parallel subagents** — up to 5 running concurrently via `spawn_parallel_subagents`
- **Worktree isolation** — risky changes in a sandboxed git worktree
- **YAML pipelines** — multi-step agent workflows in `.kutty/workflows/`

### Task Lists
- **Auto task list** — for any multi-step request, Claude automatically creates a structured task list using `todo_write`, shown as a live panel after every response
- **Live status updates** — tasks are marked `in_progress` as Claude starts them and `completed` when done
- **`/todos`** — view the current task list at any time
- Priority levels: `high` / `medium` / `low` with colour coding

### Developer Workflow
- **Hooks system** — auto-format/lint after file writes via `.kutty/hooks.yaml`
- **Custom commands** — `/your-command` from `.kutty/commands/your-command.md`
- **Plan mode** — Claude describes the plan, you approve before any writes
- **Watch mode** — auto-trigger an instruction when files change

### Session & Memory
- **Persistent memory** — facts saved in `.kutty/memory.json`, injected every session
- **Named sessions** — `/save my-feature`, fuzzy `/load my-feat`
- **Session search** — `/sessions search "auth bug"` scans message content
- **Session branching** — fork a session to explore an alternative approach
- **Named checkpoints** — `/checkpoint before-refactor`, `/rollback before-refactor`

### Terminal UX
- **`@file` references** — `@src/auth.py` injects the file into your message
- **Glob references** — `@src/utils/*.py` injects all matching files
- **Multi-line input** — end a line with `\` to continue on the next line
- **Tab completion** — slash commands and `@file` paths
- **Vim / Emacs keybindings** — configurable via `.kutty/config.yaml`
- **Reverse history search** — `Ctrl+R`
- **`/stats` dashboard** — tokens, cost, tool calls, context utilisation
- **`/tree`** — project file tree with depth control
- **Inline diff view** — coloured unified diffs before applying edits
- **Terminal notifications** — bell, tmux window title, Slack/Discord webhooks

---

## Installation

**Prerequisites:** Python 3.11+, git

```bash
git clone https://github.com/yourname/kutty-code
cd kutty-code

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install anthropic rich prompt_toolkit python-dotenv pyyaml
```

**API key:**
```bash
cp .env.example .env
# Edit .env and add your key:
# ANTHROPIC_API_KEY=sk-ant-...
```

**Run:**
```bash
python main.py
```

---

## Quick Start

```
kutty> what does this codebase do?
kutty> find all places where we handle user authentication
kutty> add input validation to the signup endpoint
kutty> run the tests and fix any failures
kutty> @src/models/user.py refactor this to use dataclasses
```

---

## Commands Reference

### Tasks
| Command | Description |
|---------|-------------|
| `/todos` | Show the current task list with status and priority |

### Session
| Command | Description |
|---------|-------------|
| `/save [name]` | Save session (optional name: `/save auth-refactor`) |
| `/load <id>` | Load a session by ID or name (fuzzy match) |
| `/sessions` | List all saved sessions |
| `/sessions search <query>` | Search session content |
| `/sessions branch <id> <name>` | Fork a session into a new branch |

### Context & Memory
| Command | Description |
|---------|-------------|
| `/context` | Show token usage and context window bar |
| `/compact` | Manually summarise old turns to free context |
| `/memory list` | Show all persistent memories |
| `/memory add <fact>` | Store a fact across sessions |
| `/memory forget <id>` | Remove a memory entry |
| `/memory search <query>` | Find relevant memories |

### Checkpoints
| Command | Description |
|---------|-------------|
| `/checkpoint <name>` | Save a named checkpoint with git SHA |
| `/checkpoint list` | List all checkpoints |
| `/rollback <name>` | Restore conversation to a checkpoint |

### Workflow
| Command | Description |
|---------|-------------|
| `/plan` | Toggle plan mode — Claude explains before writing |
| `/watch <pattern> <instruction>` | Watch files and auto-run on change |
| `/watch stop` | Stop the file watcher |
| `/pipeline <name> [task]` | Run a named YAML agent pipeline |
| `/pipeline list` | List available pipelines |
| `/pipeline new` | Create example pipeline in `.kutty/workflows/` |

### Project
| Command | Description |
|---------|-------------|
| `/index` | Rebuild codebase symbol index |
| `/tree [depth]` | Show project file tree |

### Configuration
| Command | Description |
|---------|-------------|
| `/model [name]` | Show or switch the Claude model |
| `/profile [name]` | Switch permission profile |
| `/stats` | Session statistics and estimated cost |

### Meta
| Command | Description |
|---------|-------------|
| `/help` | Full command reference |
| `/clear` | Clear conversation history |
| `/exit` | Save and exit |

---

## Tools Available to Claude

### File Operations
| Tool | Permission | Description |
|------|-----------|-------------|
| `read_file` | SAFE | Read file with line numbers |
| `write_file` | ASK | Create or overwrite a file |
| `edit_file` | ASK | Targeted search-and-replace |
| `multi_edit` | ASK | Atomic batch edits across multiple files |

### Search & Intelligence
| Tool | Permission | Description |
|------|-----------|-------------|
| `grep_search` | SAFE | Regex search across files |
| `glob_search` | SAFE | Find files by pattern |
| `search_codebase` | SAFE | Symbol + keyword search via index |
| `get_symbol_info` | SAFE | Definition and line for a named symbol |
| `get_dependency_graph` | SAFE | Import/require graph for a file |

### Git
| Tool | Permission | Description |
|------|-----------|-------------|
| `git_status` | SAFE | Structured repo state |
| `git_diff` | SAFE | Show diffs (staged / unstaged / specific file) |
| `git_log` | SAFE | Browseable commit history |
| `git_commit` | ASK | Stage and commit |
| `git_branch` | ASK | Create, switch, delete branches |
| `git_stash` | ASK | Stash / unstash changes |

### Execution
| Tool | Permission | Description |
|------|-----------|-------------|
| `bash` | DANGEROUS | Shell commands (always prompts) |
| `run_tests` | ASK | Auto-detect pytest / jest / go test / cargo |

### Web
| Tool | Permission | Description |
|------|-----------|-------------|
| `web_search` | SAFE | Search the web |
| `fetch_url` | SAFE | Fetch and extract readable content from a URL |

### Tasks
| Tool | Permission | Description |
|------|-----------|-------------|
| `todo_write` | SAFE | Create or update the session task list (full list replacement) |
| `todo_read` | SAFE | Read the current task list |

### Agents
| Tool | Permission | Description |
|------|-----------|-------------|
| `spawn_subagent` | SAFE | Spawn a specialised sub-agent |
| `spawn_parallel_subagents` | SAFE | Spawn up to 5 agents concurrently |

---

## Configuration

### `.kutty/config.yaml` (project-level)
```yaml
model: claude-sonnet-4-20250514
profile: supervised          # safe | supervised | autonomous | ci
max_tokens: 16384
keybindings: emacs           # emacs | vi

notifications:
  bell: true
  tmux: false
  webhook_url: ""            # Slack / Discord webhook URL
```

**Config hierarchy** (later overrides earlier):
```
Built-in defaults
  → ~/.kutty/config.yaml     (global)
  → .kutty/config.yaml       (project)
  → KUTTY_* env vars
  → CLI flags
```

### Permission Profiles
| Profile | Behaviour |
|---------|-----------|
| `safe` | Read-only — all write tools blocked |
| `supervised` | Default — confirm before writes |
| `autonomous` | Auto-approve writes, confirm `bash` |
| `ci` | Full auto-approve for pipelines |

```bash
# Switch at launch
KUTTY_PROFILE=autonomous python main.py

# Or at runtime
kutty> /profile autonomous
```

### `.kutty/hooks.yaml`
Auto-run commands when Kutty writes files:
```yaml
hooks:
  after_file_write:
    - command: "black {file}"
      match: "*.py"
    - command: "prettier --write {file}"
      match: "*.{js,ts,jsx,tsx}"
  before_commit:
    - command: "npm run lint"
    - command: "npm test"
```

### `.kutty/context.md`
Project-specific knowledge injected into every session:
```markdown
# Project Context

## Architecture
This is a FastAPI backend with a PostgreSQL database.
Authentication uses JWT tokens stored in Redis.

## Build & Test
- Tests: `pytest tests/ -v`
- Lint: `ruff check .`
- Start: `uvicorn app.main:app --reload`

## Coding Standards
- Always add type annotations
- Use `pnpm`, never `npm`
- Prefer dataclasses over dicts for structured data
```

### `.kutty/commands/` — Custom Slash Commands
Create reusable prompts as Markdown files:

```markdown
<!-- .kutty/commands/review-pr.md -->
Review the current git diff against main.
Check for: security issues, performance problems, missing tests, style violations.
Output structured feedback with CRITICAL / WARNING / SUGGESTION levels.
```

Usage: `/review-pr`

Parameterised with `$ARGUMENTS`:
```markdown
<!-- .kutty/commands/fix-issue.md -->
Fix GitHub issue #$ARGUMENTS following our coding standards.
Read the issue, understand the problem, implement the fix, run relevant tests.
```

Usage: `/fix-issue 42`

### `.kutty/workflows/` — Agent Pipelines
```yaml
# .kutty/workflows/implement-feature.yaml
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

Usage: `/pipeline implement-feature "add OAuth2 login"`

---

## `@file` References

Inject file contents directly into your message:

```
kutty> @src/auth.py what's wrong with the token refresh logic?

kutty> compare @src/v1/parser.py and @src/v2/parser.py

kutty> @tests/test_api.py these tests are failing, fix the implementation
```

Glob patterns work too:
```
kutty> @src/models/*.py add `updated_at` field to all models
```

---

## Persistent Memory

Facts survive across sessions and are injected into every system prompt:

```
kutty> /memory add "always use pnpm, never npm"
kutty> /memory add "tests live in tests/, run with: pytest tests/ -v"
kutty> /memory add "the main API is at src/api/routes.py"
kutty> /memory list
kutty> /memory forget a1b2c3
```

---

## Plan Mode

When enabled, Claude must explain its plan before executing any writes. You approve before anything happens:

```
kutty> /plan
Plan mode enabled.

kutty> refactor the auth module to use JWT

[Plan Mode] The agent wants to execute edit_file but plan mode requires approval.
  file_path: src/auth/tokens.py
  ...
approve? [proceed/skip/abort] > proceed
```

---

## Project Structure

```
kutty/
├── app.py                      # Main REPL + all slash commands
├── config.py                   # Hierarchical config system
├── main.py                     # Entry point
│
├── agent/
│   ├── loop.py                 # Core LLM ↔ tool loop + plan mode
│   ├── context_manager.py      # Token tracking + auto-compaction
│   ├── subagent.py             # Parallel subagents + worktree isolation
│   ├── pipeline.py             # YAML workflow runner
│   └── prompts.py              # System prompts for all agent types
│
├── tools/
│   ├── registry.py             # BaseTool + ToolRegistry
│   ├── file_read/write/edit.py # File operations
│   ├── multi_edit.py           # Atomic batch edits
│   ├── bash.py                 # Shell execution
│   ├── test_runner.py          # Test framework auto-detection
│   ├── grep_search.py          # Regex file search
│   ├── glob_search.py          # File pattern matching
│   ├── symbol_search.py        # search_codebase + get_symbol_info
│   ├── codebase/deps.py        # get_dependency_graph
│   ├── git/                    # 6 git tools
│   └── web/                    # web_search + fetch_url
│
├── hooks/
│   ├── engine.py               # Hook execution engine
│   └── loader.py               # .kutty/hooks.yaml parser
│
├── commands/
│   └── loader.py               # .kutty/commands/*.md discovery
│
├── memory/
│   ├── store.py                # .kutty/memory.json CRUD
│   └── retriever.py            # Memory → system prompt injection
│
├── session/
│   ├── manager.py              # Named sessions + search + branching
│   └── checkpoint.py           # Named checkpoints with git SHA
│
├── permissions/
│   ├── manager.py              # Permission checks with profile support
│   └── profiles.py             # safe / supervised / autonomous / ci
│
├── index/
│   └── indexer.py              # AST-based symbol indexer
│
├── context/
│   └── project.py              # .kutty/context.md loader
│
└── ui/
    ├── terminal.py             # Rich output, diffs, tree, panels
    ├── input.py                # @file refs, tab complete, vim mode
    ├── notifications.py        # Bell, tmux, webhook
    └── stats.py                # /stats dashboard
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | — | **Required.** Your Anthropic API key |
| `KUTTY_MODEL` | `claude-sonnet-4-20250514` | Model to use |
| `KUTTY_PROFILE` | `supervised` | Permission profile |
| `KUTTY_MAX_TOKENS` | `8192` | Max output tokens |
| `KUTTY_KEYBINDINGS` | `emacs` | `emacs` or `vi` |
| `KUTTY_BELL` | `1` | Set to `0` to disable terminal bell |
| `KUTTY_TMUX` | `0` | Set to `1` to enable tmux title updates |

---

## License

Apache 2.0 — see [LICENSE](LICENSE).
