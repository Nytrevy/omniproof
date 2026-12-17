import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skill" / "omniproof" / "lib"))
from omniproof import jsmut

def test_hidden_cjs_object_keys():
    assert jsmut.exports("module.exports = { total, desconto: calcularDesconto };\n") == ["desconto", "total"]
    assert jsmut.exports("module.exports = {\n  a,\n  b: impl.b,\n  c: () => 1,\n};\n") == ["a", "b", "c"]

def test_hidden_es_and_cjs_still_work():
    es = "export function a() {}\nexport const b = 1;\nexport default class C {}\nexport { d, e as f };\n// export function g() {}\n"
    assert jsmut.exports(es) == ["C", "a", "b", "d", "default", "f"]
    assert jsmut.exports("exports.h = () => 1;\nconst s = 'module.exports = { fake }';\n") == ["h"]
