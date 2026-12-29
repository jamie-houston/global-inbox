// A clone without the owner's values: the tests that drive the real commands say so and are skipped. (The Python tests run in a copy
// with made-up values: paths.py.)
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const tools = fileURLToPath(new URL("../tools", import.meta.url));
const read = spawnSync("python3", ["-B", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import at_home", tools], { encoding: "utf8" });
export const NO_VALUES = /\(FileNotFoundError\)|has no owner's values/.test(read.stderr || "") && "no owner's values on this Mac, and this drives the real commands";
