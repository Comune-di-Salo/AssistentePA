"""Motore per avvisi pagoPA del Comune di Salo' (modello 2026/2027).

Non trasmette dati: tutte le operazioni avvengono sul computer locale.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from zipfile import ZIP_DEFLATED, ZipFile
import csv
import re
import shutil
import tempfile
import unicodedata

# Nome ufficiale del pacchetto: pymupdf. "fitz" e' un alias legacy
# che alcuni ambienti PyInstaller non includono automaticamente.
import pymupdf as fitz

Progress = Callable[[int, int], None]


@dataclass
class Avviso:
    pagina: int
    destinatario: str = ""
    nome: str = ""
    cognome: str = ""
    codice_fiscale: str = ""
    errore: str = ""
    file: str = ""


def _sigla_cf(value: str, nome: bool = False) -> str:
    normalized = unicodedata.normalize("NFKD", value.upper())
    letters = "".join(c for c in normalized if "A" <= c <= "Z")
    cons = "".join(c for c in letters if c not in "AEIOU")
    vowels = "".join(c for c in letters if c in "AEIOU")
    if nome and len(cons) >= 4:
        return cons[0] + cons[2] + cons[3]
    return (cons + vowels + "XXX")[:3]


def _nome_cognome(full_name: str, cf: str) -> tuple[str, str]:
    tokens = full_name.split()
    if len(tokens) < 2:
        raise ValueError("Il nome del destinatario non e' completo")
    if len(tokens) == 2:
        return tokens[0], tokens[1]
    possibles = []
    for boundary in range(1, len(tokens)):
        n, c = " ".join(tokens[:boundary]), " ".join(tokens[boundary:])
        if _sigla_cf(c) == cf[:3]:
            possibles.append((n, c))
    if len(possibles) == 1:
        return possibles[0]
    selected = [p for p in possibles if _sigla_cf(p[0], nome=True) == cf[3:6]]
    if len(selected) == 1:
        return selected[0]
    raise ValueError("Nome o cognome composto ambiguo: modificare il cognome manualmente")


def _leggi_destinatario(page: fitz.Page) -> tuple[str, str]:
    # Il nominativo e' scritto due volte sul modello PagoPA fornito.
    top = [s.strip() for s in page.get_textbox(fitz.Rect(298, 150, 570, 190)).splitlines() if s.strip()]
    if len(top) != 1:
        raise ValueError("Destinatario non rilevato nell'intestazione")
    recipient = top[0]
    bottom = page.get_textbox(fitz.Rect(250, 462, 570, 490))
    match = re.search(r"(?m)^Destinatario\s+(.+?)\s*$", bottom)
    if not match or match.group(1).strip() != recipient:
        raise ValueError("Destinatario differente nelle due sezioni dell'avviso")
    fiscal_code = re.search(r"Cod\.\s*Fiscale\s+([A-Z0-9]{16})", page.get_text("text"))
    if not fiscal_code:
        raise ValueError("Codice fiscale del destinatario non trovato")
    return recipient, fiscal_code.group(1)


def analizza_pdf(source: Path, progress: Progress | None = None) -> list[Avviso]:
    source = Path(source)
    if not source.is_file() or source.suffix.lower() != ".pdf":
        raise ValueError("Seleziona un file PDF valido")
    records: list[Avviso] = []
    with fitz.open(source) as doc:
        if doc.needs_pass:
            raise ValueError("Il PDF e' protetto da password")
        if doc.page_count == 0:
            raise ValueError("Il PDF non contiene pagine")
        for idx in range(doc.page_count):
            page = doc[idx]
            rec = Avviso(pagina=idx + 1)
            try:
                rec.destinatario, rec.codice_fiscale = _leggi_destinatario(page)
                rec.nome, rec.cognome = _nome_cognome(rec.destinatario, rec.codice_fiscale)
            except (ValueError, RuntimeError) as exc:
                rec.errore = str(exc)
            records.append(rec)
            if progress:
                progress(idx + 1, doc.page_count)
    assegna_nomi_file(records)
    return records


def nome_file_sicuro(value: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", value).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)[:140].strip(" .")
    if not cleaned:
        return ""
    # Windows riserva questi nomi anche con un'estensione .pdf.
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if cleaned.split(".")[0].upper() in reserved:
        cleaned = "_" + cleaned
    return cleaned


def assegna_nomi_file(records: list[Avviso]) -> None:
    counts = Counter(nome_file_sicuro(r.cognome).casefold() for r in records if r.cognome.strip())
    used: set[str] = set()
    for r in records:
        surname = nome_file_sicuro(r.cognome)
        if not surname:
            r.file = ""
            continue
        if counts[surname.casefold()] > 1:
            name_part = nome_file_sicuro(r.nome) or "senza_nome"
            stem = f"{surname}_{name_part}"
        else:
            stem = surname
        name = f"{stem}.pdf"
        if name.casefold() in used:
            name = f"{stem}_pagina_{r.pagina:03}.pdf"
            n = 2
            while name.casefold() in used:
                name = f"{stem}_pagina_{r.pagina:03}_{n}.pdf"
                n += 1
        r.file = name
        used.add(name.casefold())


def _unused_folder(parent: Path, stem: str) -> Path:
    base = parent / stem
    if not base.exists() and not base.with_suffix(".zip").exists():
        return base
    num = 2
    while True:
        candidate = parent / f"{stem}_{num}"
        if not candidate.exists() and not candidate.with_suffix(".zip").exists():
            return candidate
        num += 1


def esporta_pdf(
    source: Path, records: list[Avviso], destination: Path, *,
    zip_enabled: bool = True, csv_enabled: bool = True, progress: Progress | None = None,
) -> tuple[Path, Path | None]:
    source, destination = Path(source), Path(destination)
    if not destination.is_dir():
        raise ValueError("La cartella di destinazione non esiste")
    if not records:
        raise ValueError("Analizza prima il PDF")
    assegna_nomi_file(records)
    with fitz.open(source) as doc:
        if doc.page_count != len(records) or sorted(r.pagina for r in records) != list(range(1, doc.page_count + 1)):
            raise ValueError("Il PDF e le pagine analizzate non corrispondono")
        missing = [str(r.pagina) for r in records if not r.cognome.strip() or not r.file]
        if missing:
            raise ValueError("Correggi il cognome nelle pagine: " + ", ".join(missing))
        target = _unused_folder(destination, source.stem + "_suddivisi")
        tmp_parent = Path(tempfile.mkdtemp(prefix="._dividipdf_", dir=destination))
        tmp_dir = tmp_parent / "pdf"
        tmp_dir.mkdir()
        zip_path = None
        try:
            for i, rec in enumerate(records, 1):
                one = fitz.open()
                try:
                    one.insert_pdf(doc, from_page=rec.pagina - 1, to_page=rec.pagina - 1)
                    one.save(tmp_dir / rec.file, garbage=3, deflate=True)
                finally:
                    one.close()
                if progress:
                    progress(i, len(records))
            if csv_enabled:
                with (tmp_dir / "indice_avvisi.csv").open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(["pagina", "destinatario", "cognome", "file"])
                    for rec in records:
                        writer.writerow([rec.pagina, rec.destinatario, rec.cognome, rec.file])
            if zip_enabled:
                zip_tmp = tmp_parent / "file.zip"
                with ZipFile(zip_tmp, "w", ZIP_DEFLATED) as archive:
                    for entry in sorted(tmp_dir.iterdir(), key=lambda p: p.name.casefold()):
                        archive.write(entry, arcname=entry.name)
            tmp_dir.rename(target)
            if zip_enabled:
                zip_path = target.with_suffix(".zip")
                zip_tmp.replace(zip_path)
            return target, zip_path
        finally:
            shutil.rmtree(tmp_parent, ignore_errors=True)
