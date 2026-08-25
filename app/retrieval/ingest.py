from pathlib import Path
from datetime import date, datetime
import re
import yaml

def make_json_safe(value):
    """Convert YAML values into JSON-serializable values."""

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, dict):
        return {
            key: make_json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, list):
        return [
            make_json_safe(item)
            for item in value
        ]

    return value


def parse_markdown_file(file_path: Path) -> list[dict]:
    """Parse one Markdown knowledge-base file into structured chunks."""

    text = file_path.read_text(encoding="utf-8")

    # Extract YAML front matter between --- markers.
    front_matter_match = re.match(
        r"^---\s*\n(.*?)\n---\s*\n",
        text,
        re.DOTALL,
    )

    if not front_matter_match:
        raise ValueError(f"Missing front matter: {file_path.name}")

    metadata = yaml.safe_load(front_matter_match.group(1)) or {}
    metadata = make_json_safe(metadata)

    # Remove front matter from the document body.
    body = text[front_matter_match.end():]

    # Split the document whenever a Markdown heading appears.
    sections = re.split(r"\n(?=#{1,2}\s+)", body)

    chunks = []

    current_heading = "Document Introduction"

    for section in sections:
        section = section.strip()

        if not section:
            continue

        heading_match = re.match(
            r"^(#{1,2})\s+(.+?)(?:\n(.*))?$",
            section,
            re.DOTALL,
        )

        if heading_match:
            current_heading = heading_match.group(2).strip()
            content = (heading_match.group(3) or "").strip()
        else:
            content = section

        if not content:
            continue

        chunk = {
            "filename": file_path.name,
            "document_id": metadata.get("document_id"),
            "title": metadata.get("title"),
            "status": metadata.get("status"),
            "effective_date": metadata.get("effective_date"),
            "last_reviewed": metadata.get("last_reviewed"),
            "audience": metadata.get("audience"),
            "policy_authority": metadata.get("policy_authority"),
            "supersedes": metadata.get("supersedes"),
            "superseded_by": metadata.get("superseded_by"),
            "customer_answering": metadata.get("customer_answering"),
            "heading": current_heading,
            "text": content,
        }

        chunks.append(chunk)

    return chunks


def load_knowledge_base(directory: str = "knowledge-base") -> list[dict]:
    """Parse all Markdown files in the knowledge base."""

    directory_path = Path(directory)

    all_chunks = []

    for file_path in sorted(directory_path.glob("*.md")):
        chunks = parse_markdown_file(file_path)
        all_chunks.extend(chunks)

    return all_chunks