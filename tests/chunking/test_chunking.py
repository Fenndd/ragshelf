"""Synthetic golden and invariant tests: never use the private library as fixtures."""

import hashlib
from dataclasses import replace

import pytest

from ragshelf.chunking import ChunkingError, chunk_document, document_body, format_chunk_stats
from ragshelf.config import ChunkingConfig
from ragshelf.documents import Block, Document, Metadata


class Characters:
    def count(self, text):
        return len(text)


def document(*blocks, references=(), title=None):
    return Document("synthetic.md", "fake-hash", Metadata(title=title), tuple(blocks), references)


def config(**kwargs):
    return ChunkingConfig(target_tokens=kwargs.pop("target_tokens", 32),
                          max_tokens=kwargs.pop("max_tokens", 48),
                          min_section_tokens=kwargs.pop("min_section_tokens", 0),
                          overlap_ratio=kwargs.pop("overlap_ratio", 0), **kwargs)


def assert_coverage(doc, chunks):
    assert "".join(c.text[c.overlap_chars:] for c in chunks) == document_body(doc)
    end = 0
    for c in chunks:
        assert c.start + c.overlap_chars == end
        assert c.text == document_body(doc)[c.start:c.end]
        end = c.end


def test_golden_structure_metadata_and_ids():
    doc = document(Block("heading", "Study", 1, 1), Block("paragraph", "Intro.", 1),
                   Block("heading", "Methods", 2, 2), Block("code", "a = 1\nb = 2", 3),
                   Block("caption", "Figure 1.", 3), title="Study",
                   references=(Block("paragraph", "Excluded reference.", 9),))
    chunks = chunk_document(doc, config(), Characters())
    assert [(c.text, c.heading_path, c.page_span, c.block_types, c.token_count) for c in chunks] == [
        ("Study\n\nIntro.", ("Study",), (1, 1), ("heading", "paragraph"), 13),
        ("\n\nMethods\n\na = 1\nb = 2", ("Study", "Methods"), (2, 3), ("heading", "code"), 22),
        ("\n\nFigure 1.", ("Study", "Methods"), (3, 3), ("caption",), 11),
    ]
    for i, c in enumerate(chunks):
        assert c.id == f"synthetic.md#{c.section_key}:{c.local_ordinal}-{hashlib.sha256(c.text.encode()).hexdigest()[:8]}"
        assert c.ordinal == i
        assert c.embedded_text == " > ".join(c.heading_path) + "\n\n" + c.text
        assert c.embedded_token_count == len(c.embedded_text)
    assert_coverage(doc, chunks)
    assert chunks == chunk_document(doc, config(), Characters())


@pytest.mark.parametrize("kind", ["paragraph", "list", "heading"])
@pytest.mark.parametrize("text", ["word " * 100, "Без пробелов。" * 80, "a" * 1000, "One. Two! Three? " * 30])
def test_recursive_and_unicode_fallback_lossless(kind, text):
    doc = document(Block(kind, text, 2, 1 if kind == "heading" else None))
    chunks = chunk_document(doc, config(), Characters())
    assert all(c.token_count <= 48 and not c.oversized for c in chunks)
    assert_coverage(doc, chunks)


def test_sentence_boundaries_preferred_before_hard_splitting():
    doc = document(Block("paragraph", "First sentence. Second sentence. Third sentence.", 1))
    chunks = chunk_document(doc, config(target_tokens=20, max_tokens=30), Characters())
    assert [c.text for c in chunks] == ["First sentence. ", "Second sentence. ", "Third sentence."]


@pytest.mark.parametrize("kind", ["table", "equation", "code"])
def test_oversized_atomic_block_is_alone_and_flagged(kind):
    doc = document(Block("paragraph", "before", 1), Block(kind, "x" * 70, 2),
                   Block("paragraph", "after", 3))
    chunks = chunk_document(doc, config(overlap_ratio=.15), Characters())
    oversized = [c for c in chunks if c.oversized]
    assert len(oversized) == 1
    assert oversized[0].text == "\n\n" + "x" * 70
    assert oversized[0].block_types == (kind,)
    assert oversized[0].page_span == (2, 2)
    assert not any(c.overlap_chars for c in chunks)
    assert_coverage(doc, chunks)


def test_atomic_blocks_kept_whole_under_limit():
    doc = document(*(Block(k, k * 3, 1) for k in ("table", "equation", "code", "caption")))
    chunks = chunk_document(doc, config(), Characters())
    for b in doc.blocks:
        assert sum(b.text in c.text for c in chunks) == 1
    assert_coverage(doc, chunks)


def test_oversized_caption_contract_conflict_is_explicit_content_free_error():
    with pytest.raises(ChunkingError, match="indivisible caption") as exc:
        chunk_document(document(Block("caption", "secret" * 20, 1)), config(), Characters())
    assert "secret" not in str(exc.value)


def test_small_sections_merge_with_neighbour_and_retain_body():
    doc = document(Block("heading", "A", 1, 1), Block("paragraph", "short", 1),
                   Block("heading", "B", 2, 1), Block("paragraph", "also short", 2))
    chunks = chunk_document(doc, config(min_section_tokens=20, target_tokens=48), Characters())
    assert len(chunks) == 1
    assert chunks[0].heading_path == ("A",)
    assert chunks[0].page_span == (1, 2)
    assert_coverage(doc, chunks)


def test_small_sections_merge_before_enforcing_per_chunk_maximum():
    doc = document(Block("heading", "A", 1, 1), Block("paragraph", "x" * 40, 1),
                   Block("heading", "B", 2, 1), Block("paragraph", "y" * 40, 2))
    chunks = chunk_document(doc, config(min_section_tokens=100), Characters())
    assert {c.heading_path for c in chunks} == {("A",)}
    assert len({c.section_key for c in chunks}) == 1
    assert chunks[0].section_key.startswith("g-")
    assert len(chunks) > 1
    assert all(c.token_count <= 48 for c in chunks)
    assert_coverage(doc, chunks)


def test_tiny_section_merges_into_previous_sections_tail_above_group_maximum():
    doc = document(Block("heading", "A", 1, 1), Block("paragraph", "a" * 450, 1),
                   Block("paragraph", "b" * 330, 1), Block("heading", "B", 2, 1),
                   Block("paragraph", "c" * 20, 2))
    cfg = config(target_tokens=512, max_tokens=800, min_section_tokens=100)
    chunks = chunk_document(doc, cfg, Characters())
    assert [c.token_count for c in chunks] == [453, 357]
    assert len({c.section_key for c in chunks}) == 1
    assert chunks[-1].page_span == (1, 2)
    assert_coverage(doc, chunks)


def test_overlap_is_bounded_and_exactly_removable():
    doc = document(*(Block("paragraph", s, i + 1) for i, s in enumerate(["a" * 26, "b", "c" * 26, "d"])))
    chunks = chunk_document(doc, config(overlap_ratio=.15), Characters())
    assert any(c.overlap_chars for c in chunks)
    assert all(c.overlap_chars <= int(32 * .15) for c in chunks)
    assert_coverage(doc, chunks)


def test_ids_unchanged_in_other_section_when_chunk_counts_stay_same():
    doc = document(Block("heading", "A", 1, 1), Block("paragraph", "a" * 15, 1),
                   Block("heading", "B", 2, 1), Block("paragraph", "b" * 15, 2))
    changed = replace(doc, blocks=(doc.blocks[0], Block("paragraph", "c" * 15, 1), *doc.blocks[2:]))
    before, after = [chunk_document(d, config(), Characters()) for d in (doc, changed)]
    assert before[0].id != after[0].id
    assert before[1].id == after[1].id


def test_growing_section_keeps_later_section_ids_with_changed_global_ordinals():
    doc = document(Block("heading", "A", 1, 1), Block("paragraph", "a" * 15, 1),
                   Block("heading", "B", 2, 1), Block("paragraph", "b" * 15, 2))
    changed = replace(doc, blocks=(doc.blocks[0], Block("paragraph", "a" * 100, 1), *doc.blocks[2:]))
    before, after = [chunk_document(d, config(), Characters()) for d in (doc, changed)]
    old_b = next(c for c in before if c.heading_path == ("B",))
    new_b = next(c for c in after if c.heading_path == ("B",))
    assert old_b.text == new_b.text and old_b.id == new_b.id
    assert old_b.ordinal != new_b.ordinal


def test_duplicate_sibling_headings_and_ancestry_have_distinct_keys():
    doc = document(Block("heading", "A", 1, 1), Block("heading", "Repeated", 1, 2),
                   Block("paragraph", "same body", 1), Block("heading", "Repeated", 2, 2),
                   Block("paragraph", "same body", 2), Block("heading", "B", 3, 1),
                   Block("heading", "Repeated", 3, 2), Block("paragraph", "same body", 3))
    chunks = chunk_document(doc, config(), Characters())
    repeated = [c for c in chunks if c.heading_path[-1] == "Repeated"]
    assert len({c.section_key for c in repeated}) == 3
    assert len({c.id for c in chunks}) == len(chunks)
    assert chunks == chunk_document(doc, config(), Characters())


def test_merge_membership_changes_only_affected_groups():
    doc = document(Block("heading", "A", 1, 1), Block("paragraph", "a", 1),
                   Block("heading", "B", 2, 1), Block("paragraph", "b" * 20, 2),
                   Block("heading", "C", 3, 1), Block("paragraph", "c" * 40, 3))
    changed = replace(doc, blocks=(doc.blocks[0], Block("paragraph", "a" * 40, 1), *doc.blocks[2:]))
    cfg = config(min_section_tokens=15)
    before, after = [chunk_document(d, cfg, Characters()) for d in (doc, changed)]
    assert before[0].section_key.startswith("g-")
    old_c = [c.id for c in before if c.heading_path == ("C",)]
    new_c = [c.id for c in after if c.heading_path == ("C",)]
    assert old_c and old_c == new_c
    assert_coverage(doc, before)
    assert_coverage(changed, after)


def test_empty_document_and_content_free_report():
    assert chunk_document(document(), config(), Characters()) == ()
    assert "Chunks: 0" in format_chunk_stats(())
    chunks = chunk_document(document(Block("paragraph", "sensitive text", 1)), config(), Characters())
    report = format_chunk_stats(chunks)
    assert "sensitive" not in report and "synthetic.md" not in report
    assert "min=14 median=14 p90=14 p95=14 max=14" in report
