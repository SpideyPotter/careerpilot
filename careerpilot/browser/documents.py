"""Owner-controlled document registration; browser tools receive artifact refs."""
import hashlib
from pathlib import Path


def register_document(store, run_id, relative_path, root='data/documents'):
    base = Path(root).resolve()
    path = (base / relative_path).resolve()
    if not path.is_relative_to(base) or path.suffix.lower() not in {'.pdf', '.docx'}:
        raise ValueError('Use a PDF or DOCX inside the configured document root')
    content = path.read_bytes()
    if not content or len(content) > 5_000_000:
        raise ValueError('Document must be nonempty and under 5 MB')
    sha = hashlib.sha256(content).hexdigest()
    return store.put(run_id,'browser-document:'+sha,{'relative_path':str(path.relative_to(base)),
        'sha256':sha,'name':path.name},'user.document')
