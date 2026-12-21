from finguard.policies.chunking import chunk_policy


def test_policy_chunks_preserve_paragraphs_and_overlap_within_size() -> None:
    first = "First policy clause describes invoice matching. " * 4
    second = "Second clause covers exception review. " * 4
    text = first + "\n\n" + second

    chunks = chunk_policy(text, max_chars=100, overlap_chars=20)

    assert len(chunks) > 2
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert any("First policy clause" in chunk for chunk in chunks)
    assert any("Second clause" in chunk for chunk in chunks)
    assert any(chunks[index][-20:] in chunks[index + 1] for index in range(len(chunks) - 1))


def test_empty_policy_text_has_no_chunks() -> None:
    assert chunk_policy(" \n\t ") == []
