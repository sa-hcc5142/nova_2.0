import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { spawn } from "node:child_process";

const pytestArgs = process.argv.slice(2).filter((argument) => argument !== "--run");
const venvPython = resolve("..", ".venv", "Scripts", "python.exe");
const [command, baseArgs] = existsSync(venvPython) ? [venvPython, []] : ["py", ["-3"]];
const pytest = spawn(command, [...baseArgs, "-m", "pytest", "tests", ...pytestArgs], {
  cwd: "..",
  stdio: "inherit",
});

pytest.on("error", (error) => {
  console.error(`Could not start pytest: ${error.message}`);
  process.exitCode = 1;
});

pytest.on("close", (code) => {
  process.exitCode = code ?? 1;
});
