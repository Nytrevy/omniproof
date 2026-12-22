"""Go and Rust with their real compilers. Skipped where the toolchain is missing."""
import shutil

import pytest

from conftest import write_files
from omniproof import mutation, regression
from omniproof.config import load_config
from omniproof.security import SafeRunner

GO = {
    "go.mod": "module shop\n\ngo 1.21\n",
    "price.go": ("package shop\n\nimport \"strings\"\n\n// Total applies 10% off above 100.\n"
                 "func Total(items []int) int {\n\tt := 0\n\tfor _, x := range items {\n\t\tt = t + x\n\t}\n"
                 "\tif t > 100 {\n\t\treturn t * 90 / 100\n\t}\n\treturn t\n}\n\n"
                 "func Norm(s string) string {\n\treturn strings.ToLower(s)\n}\n"),
}
GO_GOOD = ("package shop\n\nimport \"testing\"\n\nfunc TestTotal(t *testing.T) {\n"
           "\tfor _, c := range []struct {\n\t\tin   []int\n\t\twant int\n\t}{{[]int{60, 40}, 100}, {[]int{100, 1}, 90}, {[]int{100, 100}, 180}, {nil, 0}} {\n"
           "\t\tif got := Total(c.in); got != c.want {\n\t\t\tt.Fatalf(\"%v: %d\", c.in, got)\n\t\t}\n\t}\n}\n\n"
           "func TestNorm(t *testing.T) {\n\tif Norm(\"AbC\") != \"abc\" {\n\t\tt.Fatal(\"case\")\n\t}\n}\n")
GO_VACUOUS = "package shop\n\nimport \"testing\"\n\nfunc TestTotal(t *testing.T) {\n\tTotal([]int{1})\n\tNorm(\"a\")\n}\n"

RUST = {
    "Cargo.toml": "[package]\nname = \"shop\"\nversion = \"0.1.0\"\nedition = \"2021\"\n",
    "src/lib.rs": ("pub fn total(items: &[i64]) -> i64 {\n    let mut t = 0;\n    for x in items {\n        t = t + x;\n    }\n"
                   "    if t > 100 {\n        return t * 90 / 100;\n    }\n    t\n}\n\n"
                   "pub fn norm(s: &str) -> String {\n    s.to_lowercase()\n}\n"),
}
RUST_GOOD = ("use shop::{norm, total};\n\n#[test]\nfn totals() {\n    assert_eq!(total(&[60, 40]), 100);\n"
             "    assert_eq!(total(&[100, 1]), 90);\n    assert_eq!(total(&[100, 100]), 180);\n    assert_eq!(total(&[]), 0);\n}\n\n"
             "#[test]\nfn norms() {\n    assert_eq!(norm(\"AbC\"), \"abc\");\n}\n")
RUST_VACUOUS = "use shop::{norm, total};\n\n#[test]\nfn runs() {\n    total(&[1]);\n    norm(\"a\");\n}\n"

CASES = [
    pytest.param(GO, "price.go", "price_test.go", GO_GOOD, GO_VACUOUS, ["go", "test", "./..."], "Norm",
                 "func Norm(s string) string {\n\treturn strings.ToLower(s)\n}\n",
                 marks=pytest.mark.skipif(not shutil.which("go"), reason="no Go toolchain"), id="go"),
    pytest.param(RUST, "src/lib.rs", "tests/it.rs", RUST_GOOD, RUST_VACUOUS, ["cargo", "test", "-q"], "norm",
                 "pub fn norm(s: &str) -> String {\n    s.to_lowercase()\n}\n",
                 marks=pytest.mark.skipif(not shutil.which("cargo"), reason="no Rust toolchain"), id="rust"),
]


@pytest.mark.parametrize("files, src, test, good, vacuous, cmd, name, decl", CASES)
def test_real_toolchain(tmp_path, files, src, test, good, vacuous, cmd, name, decl):
    from omniproof import clike
    ratios = {}
    for label, body in (("good", good), ("vacuous", vacuous)):
        root = tmp_path / label
        root.mkdir()
        write_files(root, {**files, test: body})
        cfg = load_config(root)
        cfg["limits"]["command_timeout_s"] = 300
        runner = SafeRunner(root, cfg)
        assert clike.test_command(root, []) == cmd
        first = runner.run(cmd)
        assert first.exit_code == 0, first
        res = mutation.probe(root, src, cmd, runner, ["target"], max_mutants=6, workers=3)
        assert res["status"] == "ok" and res["total"] >= 3, res
        ratios[label] = res["ratio"]
        assert (root / src).read_text(encoding="utf-8") == files[src]
    assert ratios["good"] >= 0.8 and ratios["vacuous"] < 0.5, ratios

    base = regression.snapshot(root, cfg, runner, with_tests=False)
    write_files(root, {src: files[src].replace(decl, "").replace('import "strings"\n\n', "")})
    cur = regression.snapshot(root, cfg, runner, with_tests=False)
    rules = {f["rule"]: f for f in regression.compare(base, cur, cfg)["findings"]}
    assert name in rules["REG-REMOVED-API"]["message"]
