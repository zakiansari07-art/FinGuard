"""LangChain-based paragraph-aware policy chunking."""

from langchain_text_splitters import RecursiveCharacterTextSplitter


def chunk_policy(text: str, *, max_chars: int = 1200, overlap_chars: int = 150) -> list[str]:
    if not text.strip():
        return []
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_chars,
        chunk_overlap=overlap_chars,
        separators=["\n\n", "\n", " ", ""],
    )
    return [chunk for chunk in splitter.split_text(text.strip()) if chunk.strip()]
