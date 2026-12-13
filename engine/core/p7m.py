"""Helper condiviso deterministico per lo sbustamento di file firmati `.p7m` / `.pdf.p7m`.

Supporta buste CAdES / PKCS#7 / CMS SignedData in formato:
- binario DER o BER a lunghezza indefinita (comune nei software di firma italiani)
- PEM (`-----BEGIN PKCS7-----` / `-----BEGIN CMS-----` / `-----BEGIN SIGNED DATA-----`)
- Base64 puro senza intestazioni PEM
- buste annidate (es. `.pdf.p7m.p7m`, controfirme) fino a `MAX_UNWRAP_DEPTH` livelli

Non modifica mai il file originale firmato su disco ed espone metadati coerenti
(`extracted_from_p7m`, `has_signatures`, `filename`, `sha256_payload`).
Implementato interamente con la libreria standard Python (zero dipendenze esterne).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

OID_DATA = "1.2.840.113549.1.7.1"
OID_SIGNED_DATA = "1.2.840.113549.1.7.2"
OID_ENVELOPED_DATA = "1.2.840.113549.1.7.3"
OID_ENCRYPTED_DATA = "1.2.840.113549.1.7.6"
OID_AUTH_ENVELOPED_DATA = "1.2.840.113549.1.9.16.1.23"

MAX_UNWRAP_DEPTH = 5

_PEM_BLOCK_RE = re.compile(
    rb"-----BEGIN [A-Z0-9 _-]+-----\s*(.*?)\s*-----END [A-Z0-9 _-]+-----",
    re.DOTALL,
)
_BASE64_ALLOWED_RE = re.compile(rb"^[A-Za-z0-9+/=\s_-]+$")


class P7mError(ValueError):
    """Errore esplicito durante il parsing o la validazione di una busta `.p7m`."""


@dataclass(frozen=True, slots=True)
class UnwrappedDocument:
    """Risultato dello sbustamento trasparente di un documento (`.p7m` o nativo)."""

    payload: bytes
    filename: str
    original_filename: str
    extracted_from_p7m: bool
    has_signatures: bool
    p7m_layers: int
    encoding_format: str
    sha256_original: str
    sha256_payload: str
    is_pdf: bool


@dataclass(slots=True)
class _Asn1Node:
    tag_class: int
    constructed: bool
    tag_number: int
    raw_tag: int
    value_start: int
    value_end: int
    end_pos: int
    indefinite: bool


def is_p7m_filename(filename: str) -> bool:
    """Restituisce True se il nome file termina con `.p7m` (es. `.pdf.p7m`)."""
    return str(filename or "").strip().lower().endswith(".p7m")


def strip_p7m_extension(filename: str) -> str:
    """Rimuove uno o più suffissi `.p7m` mantenendo il nome file interno coerente."""
    raw = Path(str(filename or "documento.pdf").replace("\\", "/")).name or "documento.pdf"
    cleaned = raw
    while cleaned.lower().endswith(".p7m"):
        cleaned = cleaned[:-4]
    cleaned = cleaned.strip(" .")
    return cleaned or "documento.pdf"


def _looks_like_pdf(data: bytes) -> bool:
    if not data:
        return False
    return data[:1024].lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"%PDF-")


def _decode_pem_or_base64(data: bytes) -> tuple[bytes, str] | None:
    """Prova a decodificare una busta PEM o Base64 restituendo `(der_bytes, formato)`."""
    stripped = data.strip()
    if not stripped:
        return None

    pem_match = _PEM_BLOCK_RE.search(stripped)
    if pem_match:
        b64_body = re.sub(rb"\s+", b"", pem_match.group(1))
        try:
            decoded = base64.b64decode(b64_body, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise P7mError("Il file .p7m PEM contiene dati Base64 non validi o corrotti.") from exc
        return decoded, "pem"

    # Base64 puro senza header PEM: una busta PKCS#7 DER/BER inizia con SEQUENCE (0x30 -> 'M')
    if stripped[:1] in (b"M", b"m") and len(stripped) >= 16 and _BASE64_ALLOWED_RE.fullmatch(stripped[:4096]):
        compact = re.sub(rb"\s+", b"", stripped)
        if len(compact) % 4 == 0:
            try:
                decoded = base64.b64decode(compact, validate=True)
                if decoded[:1] == b"\x30":
                    return decoded, "base64"
            except (binascii.Error, ValueError):
                pass
    return None


def is_p7m_bytes(data: bytes) -> bool:
    """Verifica euristica rapida se i byte sembrano una busta CAdES/PKCS#7."""
    if not data:
        return False
    if _looks_like_pdf(data):
        return False
    if data[:1] == b"\x30":
        try:
            node = _read_tlv(data, 0, len(data))
            if node.tag_class == 0 and node.constructed and node.tag_number == 16:
                children = _iter_children(data, node)
                if children and children[0].tag_class == 0 and children[0].tag_number == 6:
                    oid = _decode_oid(data[children[0].value_start : children[0].value_end])
                    return oid in (
                        OID_SIGNED_DATA,
                        OID_ENVELOPED_DATA,
                        OID_ENCRYPTED_DATA,
                        OID_AUTH_ENVELOPED_DATA,
                    )
        except P7mError:
            return False
        return False
    try:
        decoded = _decode_pem_or_base64(data)
    except P7mError:
        return True
    if decoded is None:
        return False
    return is_p7m_bytes(decoded[0])


def _read_tlv(buf: bytes, offset: int, limit: int) -> _Asn1Node:
    if offset >= limit:
        raise P7mError("Busta .p7m troncata o incompleta.")
    first = buf[offset]
    tag_class = (first >> 6) & 0x03
    constructed = bool(first & 0x20)
    tag_number = first & 0x1F
    pos = offset + 1

    if tag_number == 0x1F:
        tag_number = 0
        while True:
            if pos >= limit:
                raise P7mError("Tag ASN.1 troncato nella busta .p7m.")
            b = buf[pos]
            pos += 1
            tag_number = (tag_number << 7) | (b & 0x7F)
            if not (b & 0x80):
                break

    if pos >= limit:
        raise P7mError("Lunghezza ASN.1 mancante nella busta .p7m.")
    length_byte = buf[pos]
    pos += 1

    if length_byte == 0x80:
        if not constructed:
            raise P7mError("Lunghezza indefinita non consentita su nodo ASN.1 primitivo.")
        value_start = pos
        scan = pos
        while True:
            if scan + 1 < limit and buf[scan] == 0x00 and buf[scan + 1] == 0x00:
                return _Asn1Node(
                    tag_class=tag_class,
                    constructed=constructed,
                    tag_number=tag_number,
                    raw_tag=first,
                    value_start=value_start,
                    value_end=scan,
                    end_pos=scan + 2,
                    indefinite=True,
                )
            if scan >= limit:
                raise P7mError("Marcatore di fine blocco BER (EOC) mancante nella busta .p7m.")
            child = _read_tlv(buf, scan, limit)
            scan = child.end_pos

    if length_byte < 0x80:
        length = length_byte
    else:
        num_octets = length_byte & 0x7F
        if num_octets == 0 or num_octets > 6 or pos + num_octets > limit:
            raise P7mError("Intestazione lunghezza ASN.1 non valida nella busta .p7m.")
        length = int.from_bytes(buf[pos : pos + num_octets], "big")
        pos += num_octets

    value_start = pos
    value_end = pos + length
    if value_end > limit:
        raise P7mError("Busta .p7m corrotta o troncata: lunghezza oltre la fine del file.")
    return _Asn1Node(
        tag_class=tag_class,
        constructed=constructed,
        tag_number=tag_number,
        raw_tag=first,
        value_start=value_start,
        value_end=value_end,
        end_pos=value_end,
        indefinite=False,
    )


def _iter_children(buf: bytes, node: _Asn1Node) -> list[_Asn1Node]:
    if not node.constructed:
        raise P7mError("Struttura ASN.1 attesa come composta.")
    children: list[_Asn1Node] = []
    pos = node.value_start
    while pos < node.value_end:
        child = _read_tlv(buf, pos, node.value_end)
        children.append(child)
        pos = child.end_pos
    return children


def _decode_oid(raw: bytes) -> str:
    if not raw:
        raise P7mError("OID ASN.1 vuoto nella busta .p7m.")
    first = raw[0]
    parts = [str(first // 40), str(first % 40)]
    val = 0
    for b in raw[1:]:
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            parts.append(str(val))
            val = 0
    return ".".join(parts)


def _extract_octet_string(buf: bytes, node: _Asn1Node) -> bytes:
    """Estrae i byte da un OCTET STRING primitivo o composto (BER frammentato)."""
    if node.tag_class == 0 and node.tag_number == 4:
        if not node.constructed:
            return buf[node.value_start : node.value_end]
        chunks = [_extract_octet_string(buf, child) for child in _iter_children(buf, node)]
        return b"".join(chunks)
    if node.constructed:
        children = _iter_children(buf, node)
        if len(children) == 1:
            return _extract_octet_string(buf, children[0])
        return b"".join(_extract_octet_string(buf, child) for child in children)
    raise P7mError("Contenuto CMS eContent non è un OCTET STRING valido.")


def _extract_signed_data_once(raw_bytes: bytes) -> tuple[bytes, str]:
    """Sbusta un singolo strato CMS SignedData restituendo `(payload, encoding_format)`."""
    encoding_format = "der"
    der = raw_bytes
    decoded = _decode_pem_or_base64(raw_bytes)
    if decoded is not None:
        der, encoding_format = decoded

    if not der or der[0] != 0x30:
        raise P7mError("Il file .p7m non contiene una busta ASN.1 PKCS#7/CMS valida.")

    content_info = _read_tlv(der, 0, len(der))
    if content_info.tag_class != 0 or not content_info.constructed or content_info.tag_number != 16:
        raise P7mError("ContentInfo PKCS#7 non valido.")

    top_children = _iter_children(der, content_info)
    if len(top_children) < 2 or top_children[0].tag_class != 0 or top_children[0].tag_number != 6:
        raise P7mError("ContentInfo PKCS#7 privo di OID o contenuto.")

    content_oid = _decode_oid(der[top_children[0].value_start : top_children[0].value_end])
    if content_oid in (OID_ENVELOPED_DATA, OID_ENCRYPTED_DATA, OID_AUTH_ENVELOPED_DATA):
        raise P7mError("Il file .p7m è cifrato: rimuovi prima la cifratura con il software di firma.")
    if content_oid != OID_SIGNED_DATA:
        raise P7mError(f"Tipo CMS non supportato ({content_oid}): atteso SignedData.")

    content_wrapper = top_children[1]
    if content_wrapper.tag_class != 2 or content_wrapper.tag_number != 0:
        raise P7mError("Struttura SignedData [0] mancante nella busta .p7m.")

    signed_data_nodes = _iter_children(der, content_wrapper)
    if not signed_data_nodes:
        raise P7mError("SignedData vuoto nella busta .p7m.")
    signed_data = signed_data_nodes[0]
    if signed_data.tag_class != 0 or not signed_data.constructed or signed_data.tag_number != 16:
        raise P7mError("SignedData non è una SEQUENCE ASN.1 valida.")

    sd_children = _iter_children(der, signed_data)
    if len(sd_children) < 3:
        raise P7mError("SignedData incompleto: encapContentInfo mancante.")

    # SignedData ::= SEQUENCE { version, digestAlgorithms, encapContentInfo, ... }
    encap_info = sd_children[2]
    if encap_info.tag_class != 0 or not encap_info.constructed or encap_info.tag_number != 16:
        raise P7mError("encapContentInfo non valido nella busta .p7m.")

    encap_children = _iter_children(der, encap_info)
    if not encap_children or encap_children[0].tag_class != 0 or encap_children[0].tag_number != 6:
        raise P7mError("encapContentInfo privo di eContentType.")
    if len(encap_children) < 2:
        raise P7mError("Il file .p7m contiene una firma detached priva del documento incorporato.")

    econtent_wrapper = encap_children[1]
    if econtent_wrapper.tag_class != 2 or econtent_wrapper.tag_number != 0:
        raise P7mError("Elemento eContent [0] non trovato nella busta .p7m.")

    payload = _extract_octet_string(der, econtent_wrapper)
    if not payload:
        raise P7mError("Il payload estratto dalla busta .p7m è vuoto.")
    if encoding_format == "der" and content_info.indefinite:
        encoding_format = "ber-indefinite"
    return payload, encoding_format


def extract_p7m_payload(
    data: bytes,
    *,
    filename: str = "",
    require_pdf: bool = False,
) -> UnwrappedDocument:
    """Estrae il payload interno da una busta `.p7m` (singola o multi-firma annidata)."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise P7mError("Contenuto .p7m vuoto o non leggibile.")
    raw = bytes(data)
    orig_sha = hashlib.sha256(raw).hexdigest()
    orig_name = Path(str(filename or "documento.pdf.p7m").replace("\\", "/")).name or "documento.pdf.p7m"

    current = raw
    layers = 0
    first_encoding = "der"
    while layers < MAX_UNWRAP_DEPTH:
        if layers > 0 and not is_p7m_bytes(current):
            break
        payload, enc_fmt = _extract_signed_data_once(current)
        if layers == 0:
            first_encoding = enc_fmt
        current = payload
        layers += 1
        if not is_p7m_bytes(current):
            break
    else:
        if is_p7m_bytes(current):
            raise P7mError("Troppi livelli di buste .p7m annidate.")

    is_pdf = _looks_like_pdf(current)
    if require_pdf and not is_pdf:
        raise P7mError("Il file .p7m non contiene un documento PDF valido.")

    clean_name = strip_p7m_extension(orig_name)
    if is_pdf and not clean_name.lower().endswith(".pdf"):
        clean_name = f"{clean_name}.pdf"

    return UnwrappedDocument(
        payload=current,
        filename=clean_name,
        original_filename=orig_name,
        extracted_from_p7m=True,
        has_signatures=True,
        p7m_layers=layers,
        encoding_format=first_encoding,
        sha256_original=orig_sha,
        sha256_payload=hashlib.sha256(current).hexdigest(),
        is_pdf=is_pdf,
    )


def unwrap_document_bytes(
    data: bytes,
    filename: str = "",
    *,
    require_pdf: bool = False,
) -> UnwrappedDocument:
    """Helper unificato: sbusta se `.p7m`/PKCS#7, altrimenti restituisce il documento invariato."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise P7mError("Il documento caricato è vuoto.")
    raw = bytes(data)
    orig_name = Path(str(filename or "documento.pdf").replace("\\", "/")).name or "documento.pdf"

    if is_p7m_filename(orig_name) or is_p7m_bytes(raw):
        return extract_p7m_payload(raw, filename=orig_name, require_pdf=require_pdf)

    is_pdf = _looks_like_pdf(raw)
    if require_pdf and not is_pdf:
        raise ValueError("Il file selezionato non è un PDF valido")

    sha = hashlib.sha256(raw).hexdigest()
    return UnwrappedDocument(
        payload=raw,
        filename=orig_name,
        original_filename=orig_name,
        extracted_from_p7m=False,
        has_signatures=False,
        p7m_layers=0,
        encoding_format="native",
        sha256_original=sha,
        sha256_payload=sha,
        is_pdf=is_pdf,
    )


def unwrap_document_path(
    path: Path | str,
    *,
    require_pdf: bool = False,
) -> UnwrappedDocument:
    """Legge un file da disco in sola lettura e ne restituisce il payload sbustato."""
    src = Path(path)
    if not src.is_file():
        raise FileNotFoundError(f"File non trovato: {src}")
    return unwrap_document_bytes(src.read_bytes(), src.name, require_pdf=require_pdf)


def _encode_der_length(length: int) -> bytes:
    if length < 0x80:
        return bytes([length])
    size_bytes = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(size_bytes)]) + size_bytes


def _der_tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag]) + _encode_der_length(len(body)) + body


def _ber_indefinite_tlv(tag: int, body: bytes) -> bytes:
    return bytes([tag, 0x80]) + body + b"\x00\x00"


def build_test_p7m(
    payload: bytes,
    *,
    as_pem: bool = False,
    indefinite_ber: bool = False,
) -> bytes:
    """Costruisce una busta CMS SignedData minimale per test unitari e smoke check."""
    oid_data = _der_tlv(0x06, bytes.fromhex("2a864886f70d010701"))  # 1.2.840.113549.1.7.1
    oid_signed_data = _der_tlv(0x06, bytes.fromhex("2a864886f70d010702"))  # 1.2.840.113549.1.7.2

    if indefinite_ber and len(payload) > 4:
        mid = len(payload) // 2
        octet = _ber_indefinite_tlv(
            0x24,
            _der_tlv(0x04, payload[:mid]) + _der_tlv(0x04, payload[mid:]),
        )
        econtent = _ber_indefinite_tlv(0xA0, octet)
        encap_info = _ber_indefinite_tlv(0x30, oid_data + econtent)
    else:
        octet = _der_tlv(0x04, payload)
        econtent = _der_tlv(0xA0, octet)
        encap_info = _der_tlv(0x30, oid_data + econtent)

    version = _der_tlv(0x02, b"\x01")
    digest_algs = _der_tlv(0x31, b"")
    signer_infos = _der_tlv(0x31, b"")
    sd_body = version + digest_algs + encap_info + signer_infos

    if indefinite_ber:
        signed_data = _ber_indefinite_tlv(0x30, sd_body)
        content_wrapper = _ber_indefinite_tlv(0xA0, signed_data)
        der = _ber_indefinite_tlv(0x30, oid_signed_data + content_wrapper)
    else:
        signed_data = _der_tlv(0x30, sd_body)
        content_wrapper = _der_tlv(0xA0, signed_data)
        der = _der_tlv(0x30, oid_signed_data + content_wrapper)

    if as_pem:
        b64 = base64.encodebytes(der).decode("ascii")
        return f"-----BEGIN PKCS7-----\n{b64}-----END PKCS7-----\n".encode("ascii")
    return der


__all__ = [
    "MAX_UNWRAP_DEPTH",
    "P7mError",
    "UnwrappedDocument",
    "build_test_p7m",
    "extract_p7m_payload",
    "is_p7m_bytes",
    "is_p7m_filename",
    "strip_p7m_extension",
    "unwrap_document_bytes",
    "unwrap_document_path",
]
