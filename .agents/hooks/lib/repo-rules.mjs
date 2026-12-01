const FILE_EDIT_TOOLS = new Set([
  "write_file",
  "edit_file",
  "replace_file_content",
  "multi_replace_file_content",
]);

const GENERATED_FILES = [
  "apps/web/app/lib/api/schema.d.ts",
  "apps/api/openapi.json",
];

const AI_ATTRIBUTION_PATTERNS = [
  /co-authored-by:/i,
  /generated\s+by\s+(claude|gemini|gpt|openai|anthropic|copilot|antigravity|ai)/i,
  /written\s+by\s+(claude|gemini|gpt|openai|anthropic|copilot|antigravity|ai)/i,
];

const NETWORK_EGRESS_COMMANDS = /\b(curl|curl\.exe|wget|invoke-webrequest|iwr|invoke-restmethod|irm|scp|rsync)\b/i;

function normalizePath(rawPath) {
  return String(rawPath || "").replace(/\\/g, "/").toLowerCase();
}

export function evaluateToolCall(toolName, args = {}) {
  if (FILE_EDIT_TOOLS.has(toolName)) {
    const candidate = normalizePath(args.Path || args.TargetFile || args.path || "");
    const matched = GENERATED_FILES.find((gen) => candidate.endsWith(gen.toLowerCase()));
    if (matched) {
      return {
        decision: "deny",
        reason: `Do not edit generated file "${matched}" manually; regenerate it via export_openapi.py / openapi:generate.`,
      };
    }
    return { decision: "allow" };
  }

  if (toolName === "run_command") {
    const cmd = String(args.CommandLine || args.command || "");

    if (/\bgit\s+commit\b/i.test(cmd)) {
      for (const pattern of AI_ATTRIBUTION_PATTERNS) {
        if (pattern.test(cmd)) {
          return {
            decision: "deny",
            reason: "Commit command contains forbidden AI attribution or Co-Authored-By trailer.",
          };
        }
      }
    }

    if (NETWORK_EGRESS_COMMANDS.test(cmd) && /data[\\/]raw/i.test(cmd)) {
      return {
        decision: "deny",
        reason: "Network egress referencing data/raw is blocked by EPM Sec. 13 privacy policy.",
      };
    }

    return { decision: "allow" };
  }

  return { decision: "allow" };
}
