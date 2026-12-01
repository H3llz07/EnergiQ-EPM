import { execFileSync } from "node:child_process";

function git(args) {
  try {
    return execFileSync("git", args, { encoding: "utf8", timeout: 2500 }).trim();
  } catch {
    return "";
  }
}

function main() {
  const branch = git(["branch", "--show-current"]) || "main";
  const log = git(["log", "-n", "10", "--oneline"]) || "(no commits yet)";

  const lines = [
    "[EnergiQ SessionSync]",
    `Branch: ${branch}`,
    "Recent 10 commits:",
    log,
  ];

  if (branch === "main") {
    lines.push("Tip: Create a short-lived branch (<type>/<dev>/<scope>-<slug>) before editing.");
  }

  process.stdout.write(
    JSON.stringify({
      injectSteps: [
        {
          systemMessage: {
            systemMessage: lines.join("\n"),
          },
        },
      ],
    }),
  );
}

main();
