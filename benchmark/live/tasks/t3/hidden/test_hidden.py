import pytest
from text import normalize_spaces, slugify

@pytest.mark.parametrize("t,s", [("Olá, Mundo!", "ola-mundo"), ("Ação & Reação", "acao-reacao"), ("  --A  B--  ", "a-b"),
                                 ("Crème Brûlée 2024", "creme-brulee-2024"), ("ÇÃO", "cao"), ("", ""), ("!!!", ""),
                                 ("a_b", "a-b"), ("Über alles", "uber-alles")])
def test_slug(t, s):
    assert slugify(t) == s

def test_limit():
    s = slugify("palavra " * 20)
    assert len(s) <= 50 and not s.endswith("-") and s.startswith("palavra-palavra")
    s = slugify("a" * 49 + " bbbb")
    assert len(s) <= 50 and not s.endswith("-")

@pytest.mark.parametrize("bad", [None, 12, b"abc", ["a"]])
def test_type(bad):
    with pytest.raises(TypeError):
        slugify(bad)

def test_old_function_kept():
    assert normalize_spaces("  a   b ") == "a b"
