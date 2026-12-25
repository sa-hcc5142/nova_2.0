import { spawn } from "node:child_process";

const pytestArgs = process.argv.slice(2).filter((argument) => argument !== "--run");
const pytest = spawn("py", ["-m", "pytest", "tests", ...pytestArgs], {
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
