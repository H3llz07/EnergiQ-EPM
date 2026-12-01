import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";

const openApiPath = path.resolve("apps/api/openapi.json");
const webPkgPath = path.resolve("apps/web/package.json");
const schemaTsPath = path.resolve("apps/web/app/lib/api/schema.d.ts");

if (!fs.existsSync(openApiPath)) {
  console.error("Missing apps/api/openapi.json. Run: uv run python scripts/export_openapi.py");
  process.exit(1);
}

const parsed = JSON.parse(fs.readFileSync(openApiPath, "utf8"));
if (!parsed.openapi || !parsed.paths || Object.keys(parsed.paths).length === 0) {
  console.error("Invalid apps/api/openapi.json: missing openapi or paths.");
  process.exit(1);
}

if (!fs.existsSync(webPkgPath)) {
  console.log(
    `Wave 0 check OK: apps/api/openapi.json valid (${Object.keys(parsed.paths).length} paths). Web package not scaffolded yet.`,
  );
  process.exit(0);
}

if (!fs.existsSync(schemaTsPath)) {
  console.error("Missing apps/web/app/lib/api/schema.d.ts. Run: pnpm --dir apps/web run openapi:generate");
  process.exit(1);
}

const tmpFile = path.join(os.tmpdir(), `energiq-schema-check-${process.pid}.d.ts`);
try {
  const pnpmArgs = ["--dir", "apps/web", "exec", "openapi-typescript", openApiPath, "-o", tmpFile];
  if (process.platform === "win32") {
    execFileSync(process.env.ComSpec || "cmd.exe", ["/c", "pnpm.cmd", ...pnpmArgs], {
      stdio: "pipe",
    });
  } else {
    execFileSync("pnpm", pnpmArgs, { stdio: "pipe" });
  }

  const current = fs.readFileSync(schemaTsPath, "utf8").replace(/\r\n/g, "\n");
  const expected = fs.readFileSync(tmpFile, "utf8").replace(/\r\n/g, "\n");

  if (current !== expected) {
    console.error("OpenAPI drift detected between apps/api/openapi.json and apps/web/app/lib/api/schema.d.ts!");
    console.error("Run: pnpm --dir apps/web run openapi:generate");
    process.exit(1);
  }
  console.log("OpenAPI schema.d.ts drift check passed.");
} finally {
  if (fs.existsSync(tmpFile)) {
    fs.unlinkSync(tmpFile);
  }
}
