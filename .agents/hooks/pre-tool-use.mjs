import fs from "node:fs";
import { evaluateToolCall } from "./lib/repo-rules.mjs";

function main() {
  const raw = fs.readFileSync(0, "utf8").trim();
  if (!raw) {
    process.stdout.write(JSON.stringify({ decision: "allow" }));
    return;
  }

  const input = JSON.parse(raw);
  const toolCall = input.toolCall || {};
  const name = toolCall.name || toolCall.toolName || "";
  const args = toolCall.args || toolCall.arguments || {};

  const result = evaluateToolCall(name, args);
  process.stdout.write(JSON.stringify(result));
}

main();
