// Loaded into every Node process of a run (projects.py, NODE_OPTIONS): a project's tests must not open pages in the browser of whoever runs the benchmark.
// h3 guards its own tests by overwriting SystemRoot, but on Windows the variable can arrive as SYSTEMROOT, and then ten tabs of h3.dev open per test run.
const cp = require("node:child_process");
const opener = /(^|[\\/])(rundll32|xdg-open|open|wslview|explorer|sensible-browser)(\.exe)?$/i;
const spawn = cp.spawn;
cp.spawn = function (cmd, ...rest) {
  return opener.test(String(cmd)) ? spawn.call(this, process.execPath, ["-e", "0"], { stdio: "ignore" }) : spawn.call(this, cmd, ...rest);
};
require("node:module").syncBuiltinESMExports();
