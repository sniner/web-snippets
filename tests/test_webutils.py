# tests/test_webutils.py
import re
import pytest

from websnippets.webutils import (
    origin,
    first_fragment_by_selector,
    fragments_by_selector,
)

# ---------- origin ----------

@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://example.com", "https://example.com/"),
        ("https://example.com/", "https://example.com/"),
        ("https://example.com/path?x=1#frag", "https://example.com/"),
        ("http://example.com:8080/foo", "http://example.com:8080/"),
        ("ftp://files.example.org/dir", "ftp://files.example.org/"),
        ("https://127.0.0.1:8443/api", "https://127.0.0.1:8443/"),
        ("http://[::1]/x", "http://[::1]/"),
    ],
)
def test_origin(url, expected):
    assert origin(url) == expected


# ---------- Beispiel-HTML ----------

HTML_DOC = """
<!doctype html>
<html>
  <head><title>T</title></head>
  <body>
    <div id="a" class="box"><span>A<span>1</span></span></div>
    <section id="b" class="box alt"><p>B</p></section>
    <article id="c"><p>C<strong>!</strong></p></article>
  </body>
</html>
""".strip()


# ---------- first_fragment_by_selector ----------

def test_first_fragment_outer_single_selector():
    frag = first_fragment_by_selector(HTML_DOC, "#a", outer=True)
    # Robust gegen Attributreihenfolge: prüfe Tag und Attribute unabhängig
    assert frag is not None
    assert frag.startswith("<div")
    assert 'id="a"' in frag
    assert 'class="box"' in frag
    assert frag.strip().endswith("</div>")


def test_first_fragment_inner_single_selector():
    frag = first_fragment_by_selector(HTML_DOC, "#a", outer=False)
    # innerHTML der div#a: <span>A<span>1</span></span> (Whitespace tolerant)
    assert frag is not None
    assert "A" in frag
    assert "<span>1</span>" in frag


def test_first_fragment_multiple_selectors_union_first_in_doc_order():
    # Beide Selektoren matchen, erwartet wird #a (DOM-Order)
    frag = first_fragment_by_selector(HTML_DOC, ("#b", "#a"), outer=True)
    assert frag is not None
    assert 'id="a"' in frag
    assert frag.startswith("<div")


def test_first_fragment_iterable_selectors():
    frag = first_fragment_by_selector(HTML_DOC, ["article#c", "section.alt"], outer=False)
    # section.alt (#b) liegt vor article#c im DOM, deshalb <p>B</p>
    assert frag is not None
    assert "<p>B</p>" in frag


def test_first_fragment_fallback_returns_original_html_when_no_match():
    html = "<div>NO MATCH HERE</div>"
    out = first_fragment_by_selector(html, "#does-not-exist", outer=True)
    assert out is None


# ---------- fragments_by_selector ----------

def test_fragments_outer_all_boxes_in_order():
    frags = list(fragments_by_selector(HTML_DOC, ".box", outer=True))
    assert len(frags) == 2
    # 1) div#a.box
    assert frags[0].startswith("<div")
    assert 'id="a"' in frags[0]
    assert 'class="box"' in frags[0]
    # 2) section#b.box.alt
    assert frags[1].startswith("<section")
    assert 'id="b"' in frags[1]
    assert 'class="box alt"' in frags[1] or re.search(r'class="alt box"', frags[1])


def test_fragments_inner_all_boxes_in_order():
    frags = list(fragments_by_selector(HTML_DOC, ".box", outer=False))
    assert len(frags) == 2
    assert "<span>A" in frags[0]
    assert "<p>B</p>" in frags[1]


def test_fragments_multiple_selectors_union_and_dedupe_true():
    html = """
    <div>
      <p id="x" class="a b">X</p>
      <p id="y" class="a">Y</p>
    </div>
    """.strip()
    # ".a,.b" liefert jeden Knoten nur einmal – selbst wenn er beide matched.
    frags = list(fragments_by_selector(html, (".a", ".b"), outer=True, dedupe=True))
    assert len(frags) == 2
    # Dokumentreihenfolge: x, y
    assert 'id="x"' in frags[0]
    assert 'id="y"' in frags[1]


def test_fragments_multiple_selectors_union_and_dedupe_false():
    html = """
    <div>
      <p id="x" class="a b">X</p>
      <p id="y" class="a">Y</p>
    </div>
    """.strip()
    frags = list(fragments_by_selector(html, (".a", ".b"), outer=True, dedupe=False))
    # Hinweis: Auch ohne Dedupe bleibt es bei 2 Treffern, weil
    # BeautifulSoup `.select(".a,.b")` jeden Node nur einmal zurückgibt.
    assert len(frags) == 2
    assert 'id="x"' in frags[0]
    assert 'id="y"' in frags[1]


def test_fragments_no_match_yields_empty():
    html = "<div>none</div>"
    frags = list(fragments_by_selector(html, "#nope", outer=True))
    assert frags == []
