"""Upload validation and storage for patient documents (D5 2.4, FR-09, SR-10).

Permitted: PDF, JPEG and PNG, at most MAX_UPLOAD_BYTES. The extension must match the magic bytes,
images are re-encoded (dropping metadata and anything appended to the image), PDFs with active
content are refused, and every file is scanned by ClamAV before it is stored under a random name
outside any web-served folder (ASVS V5.1.1, V5.2.1, V5.2.2, V5.3.1, V5.3.2, V5.4.3).
"""
import io
import os
import re
import socket
import struct
import uuid
import zlib
from dataclasses import dataclass
from pathlib import Path
from PIL import Image
from ..config import get_settings

TYPES = {  # extension -> (content type, magic bytes)
    ".pdf": ("application/pdf", (b"%PDF-",)),
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
}
PDF_ACTIVE_CONTENT = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFile|OpenAction|AA|RichMedia|XFA)\b")
# PDF names may spell any byte as #xx (/J#61vaScript is /JavaScript), and objects can sit inside
# compressed streams, so both are decoded before the check (D6 2.4).
PDF_NAME_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")
PDF_STREAM = re.compile(rb"stream\r?\n(.*?)endstream", re.S)
# Content we cannot decode and inspect is refused rather than trusted.
PDF_UNINSPECTABLE = re.compile(rb"/(Encrypt|ASCIIHexDecode|ASCII85Decode|LZWDecode|RunLengthDecode|Crypt|AHx|A85|LZW|RL)\b")
PDF_MAX_INFLATED_BYTES = 50 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000


class UploadRejected(Exception):
    def __init__(self, status_code: int, detail: str, reason: str):
        super().__init__(detail); self.status_code = status_code; self.detail = detail; self.reason = reason


@dataclass
class CleanFile:
    data: bytes
    content_type: str
    extension: str
    scan_status: str


def safe_display_name(filename: str | None) -> str:
    """User-supplied names are only kept for display, never used in a path (ASVS V5.3.2, V5.4.2)."""
    name = Path(filename or "document").name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .") or "document"
    return name[:100]


def validate_upload(filename: str | None, data: bytes) -> CleanFile:
    s = get_settings()
    if len(data) > s.max_upload_bytes: raise UploadRejected(413, "File is larger than 10 MB", "too_large")
    if not data: raise UploadRejected(422, "File is empty", "empty")
    extension = Path(filename or "").suffix.lower()
    if extension not in TYPES: raise UploadRejected(415, "Only PDF, JPEG and PNG files are accepted", "type_not_allowed")
    content_type, signatures = TYPES[extension]
    if not any(data.startswith(signature) for signature in signatures):
        raise UploadRejected(415, "File content does not match its extension", "magic_mismatch")
    if content_type == "application/pdf":
        check_pdf(data)
    else:
        data = reencode_image(data, "PNG" if content_type == "image/png" else "JPEG")
    scan_status = scan_for_malware(data)
    return CleanFile(data=data, content_type=content_type, extension=".jpg" if extension == ".jpeg" else extension, scan_status=scan_status)


def pdf_layers(data: bytes) -> list[bytes]:
    """The raw file plus every Flate-compressed stream, each with #xx name escapes decoded."""
    layers, budget = [data], PDF_MAX_INFLATED_BYTES
    for match in PDF_STREAM.finditer(data):
        inflater = zlib.decompressobj()
        try: inflated = inflater.decompress(match.group(1), budget + 1)
        except zlib.error: continue  # not Flate (for example a JPEG image stream): nothing hidden in it
        budget -= len(inflated)
        if budget < 0 or inflater.unconsumed_tail: raise UploadRejected(422, "PDF compressed content is too large", "pdf_bomb")
        layers.append(inflated)
    return [PDF_NAME_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), layer) for layer in layers]


def check_pdf(data: bytes):
    for layer in pdf_layers(data):
        if PDF_UNINSPECTABLE.search(layer): raise UploadRejected(422, "Encrypted or unusually encoded PDFs are not accepted", "pdf_uninspectable")
        if PDF_ACTIVE_CONTENT.search(layer): raise UploadRejected(422, "PDF files with active content are not accepted", "pdf_active_content")


def reencode_image(data: bytes, image_format: str) -> bytes:
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as probe: probe.verify()
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if image_format == "JPEG" and image.mode not in ("RGB", "L"): image = image.convert("RGB")
            output = io.BytesIO(); image.save(output, format=image_format)  # new file: no EXIF, no trailing payload
            return output.getvalue()
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        raise UploadRejected(422, "Image could not be processed", "image_invalid")


def scan_for_malware(data: bytes) -> str:
    """Scan with clamd's INSTREAM command. Fails closed when scanning is required (production)."""
    s = get_settings()
    if not s.clamav_host:
        if s.require_malware_scan: raise UploadRejected(503, "Malware scanner unavailable", "scanner_unavailable")
        return "not_scanned"
    try:
        with socket.create_connection((s.clamav_host, s.clamav_port), timeout=30) as conn:
            conn.sendall(b"zINSTREAM\0")
            for start in range(0, len(data), 65536):
                chunk = data[start:start + 65536]; conn.sendall(struct.pack(">I", len(chunk)) + chunk)
            conn.sendall(struct.pack(">I", 0))
            reply = conn.recv(4096).decode(errors="replace").strip("\0 \n")
    except OSError:
        if s.require_malware_scan: raise UploadRejected(503, "Malware scanner unavailable", "scanner_unavailable")
        return "not_scanned"
    if reply.endswith("OK"): return "clean"
    if "FOUND" in reply: raise UploadRejected(422, "File was rejected by the malware scanner", "malware_found")
    raise UploadRejected(503, "Malware scanner error", "scanner_error")


def storage_dir() -> Path:
    path = Path(get_settings().upload_dir); path.mkdir(parents=True, exist_ok=True); return path


def store(clean: CleanFile) -> str:
    stored_name = uuid.uuid4().hex
    target = storage_dir() / stored_name
    with open(target, "xb") as handle: handle.write(clean.data)
    try: os.chmod(target, 0o600)
    except OSError: pass
    return stored_name


def stored_path(stored_name: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", stored_name): raise ValueError("invalid stored name")
    return storage_dir() / stored_name
