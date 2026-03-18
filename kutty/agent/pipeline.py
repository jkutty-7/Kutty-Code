"""Agent pipeline system (3.4) — YAML-defined multi-step workflows.

Workflow files live in .kutty/workflows/<name>.yaml

Example workflow:
  name: implement-feature
  steps:
    - agent: plan
      prompt: "Analyze the codebase and create a plan for: {task}"
      output: plan
    - agent: implement
      prompt: "Implement this plan:\n{plan}"
      output: changes
    - agent: test
      prompt: "Run all tests and fix any failures from recent changes"
      output: test_results
    - agent: review
      prompt: "Review the changes and suggest improvements"
      output: review
"""

import re
from pathlib import Path

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

from ..ui.terminal import TerminalUI

WORKFLOWS_DIR = ".kutty/workflows"


class PipelineRunner:
    def __init__(self, subagent_manager, ui: TerminalUI, working_dir: Path):
        self.subagent_manager = subagent_manager
        self.ui = ui
        self.working_dir = working_dir

    def list_workflows(self) -> list[str]:
        """Return names of available workflow files."""
        wf_dir = self.working_dir / WORKFLOWS_DIR
        if not wf_dir.exists():
            return []
        return [f.stem for f in wf_dir.glob("*.yaml")] + [f.stem for f in wf_dir.glob("*.yml")]

    def load_workflow(self, name: str) -> dict | None:
        """Load and parse a workflow YAML file by name."""
        if not HAS_YAML:
            self.ui.show_error("pyyaml not installed. Run: pip install pyyaml")
            return None

        wf_dir = self.working_dir / WORKFLOWS_DIR
        for ext in ("yaml", "yml"):
            path = wf_dir / f"{name}.{ext}"
            if path.exists():
                try:
                    with open(path, encoding="utf-8") as f:
                        return yaml.safe_load(f)
                except Exception as e:
                    self.ui.show_error(f"Error parsing {path}: {e}")
                    return None

        self.ui.show_error(f"Workflow '{name}' not found in {wf_dir}")
        return None

    def run(self, name: str, initial_vars: dict | None = None) -> dict:
        """Run a named workflow. Returns final context dict with all step outputs."""
        workflow = self.load_workflow(name)
        if not workflow:
            return {}

        wf_name = workflow.get("name", name)
        steps = workflow.get("steps", [])

        if not steps:
            self.ui.show_error(f"Workflow '{name}' has no steps.")
            return {}

        self.ui.console.print(f"\n[bold cyan]Pipeline: {wf_name}[/bold cyan]  ({len(steps)} steps)\n")

        # Context dict — accumulates outputs from each step
        context: dict[str, str] = dict(initial_vars or {})

        for i, step in enumerate(steps, 1):
            agent_type = step.get("agent", "general")
            prompt_template = step.get("prompt", "")
            output_key = step.get("output", f"step_{i}_output")
            step_name = step.get("name", f"Step {i}: {agent_type}")

            # Substitute {variable} placeholders from previous outputs
            prompt = _substitute(prompt_template, context)

            self.ui.console.print(
                f"[bold magenta]▶ Step {i}/{len(steps)}:[/bold magenta] "
                f"[cyan]{step_name}[/cyan]  [dim](agent: {agent_type})[/dim]"
            )

            try:
                result = self.subagent_manager.spawn(
                    agent_type=agent_type,
                    task=prompt,
                    context=context.get("__pipeline_context__", ""),
                )
            except Exception as e:
                result = f"Error in step {i}: {e}"
                self.ui.show_error(result)

            context[output_key] = result

            # Show a brief preview of the step result
            preview = result[:300] + "..." if len(result) > 300 else result
            self.ui.console.print(f"  [dim]{preview}[/dim]\n")

        self.ui.console.print(f"[bold green]Pipeline '{wf_name}' complete.[/bold green]\n")
        return context

    def run_inline(self, yaml_text: str, initial_vars: dict | None = None) -> dict:
        """Run a pipeline from inline YAML text."""
        if not HAS_YAML:
            self.ui.show_error("pyyaml not installed. Run: pip install pyyaml")
            return {}
        try:
            workflow = yaml.safe_load(yaml_text)
        except Exception as e:
            self.ui.show_error(f"Invalid YAML: {e}")
            return {}

        # Save to a temp name and run
        name = workflow.get("name", "inline")
        wf_dir = self.working_dir / WORKFLOWS_DIR
        wf_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = wf_dir / f"__inline_{name}.yaml"
        tmp_path.write_text(yaml_text, encoding="utf-8")
        try:
            return self.run(f"__inline_{name}", initial_vars)
        finally:
            tmp_path.unlink(missing_ok=True)

    def create_workflow_dir(self) -> Path:
        """Create the workflows directory and a starter example."""
        wf_dir = self.working_dir / WORKFLOWS_DIR
        wf_dir.mkdir(parents=True, exist_ok=True)

        example = wf_dir / "implement-feature.yaml"
        if not example.exists():
            example.write_text(
                "name: implement-feature\n"
                "steps:\n"
                "  - agent: plan\n"
                "    prompt: \"Analyze the codebase and create an implementation plan for: {task}\"\n"
                "    output: plan\n"
                "  - agent: implement\n"
                "    prompt: \"Implement the following plan:\\n{plan}\"\n"
                "    output: changes\n"
                "  - agent: test\n"
                "    prompt: \"Run all tests and fix any failures from the recent changes\"\n"
                "    output: test_results\n"
                "  - agent: review\n"
                "    prompt: \"Review the changes made and suggest improvements\"\n"
                "    output: review\n",
                encoding="utf-8",
            )
        return wf_dir


def _substitute(template: str, context: dict) -> str:
    """Replace {variable} placeholders with values from context."""
    def replacer(m):
        key = m.group(1)
        return context.get(key, m.group(0))  # leave unchanged if key not found
    return re.sub(r"\{(\w+)\}", replacer, template)
