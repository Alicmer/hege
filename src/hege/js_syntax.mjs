import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { stripTypeScriptTypes } from "node:module";

const file = process.argv[2];
if (!file) {
  console.error("usage: node js_syntax.mjs <file>");
  process.exit(2);
}

const ext = path.extname(file).toLowerCase();
let checkPath = file;
let tempPath = null;

if ([".ts", ".tsx", ".mts", ".cts"].includes(ext)) {
  const source = fs.readFileSync(file, "utf8");
  let code;
  try {
    code = stripTypeScriptTypes(source, { mode: "strip" });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    console.error(message);
    process.exit(1);
  }
  tempPath = path.join(os.tmpdir(), `hege-syntax-${process.pid}-${Date.now()}.mjs`);
  fs.writeFileSync(tempPath, code);
  checkPath = tempPath;
}

const result = spawnSync(process.execPath, ["--check", checkPath], {
  encoding: "utf8",
});

if (tempPath) {
  fs.unlinkSync(tempPath);
}

if (result.status !== 0) {
  const message = (result.stderr || result.stdout || "syntax error").trim();
  console.error(message.split("\n").find((line) => line.includes("Error") || line.includes("SyntaxError")) || message);
  process.exit(1);
}
