"""Prototipo locale di separazione PDF in quattro moduli standard.

Riconosce le pagine INIZIALI via geometria ORB, sia in PDF testuali
sia nelle scansioni. Non usa OCR e non invia documenti online.

Uso:
  python dividi_moduli.py "file_input.pdf" --out "cartella_risultati"
  python dividi_moduli.py "file_input.pdf" --references "cartella_modelli" --out "..."
"""
from __future__ import annotations
import argparse
import csv
import re
import sys
import shutil
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pymupdf as fitz

REFS = (
    ("Esenzione DURC", "Esenzione DURC.pdf", "Esenzione_DURC"),
    ("Dichiarazione requisiti", "Dichiarazione requisiti.pdf", "Dichiarazione_requisiti"),
    ("Conto corrente dedicato", "Conto corrente dedicato.pdf", "Conto_corrente_dedicato"),
    ("Comunicazione CCNL", "Comunicazione CCNL.pdf", "Comunicazione_CCNL"),
)
MIN_INLIER = 100  # conservativo per il campione fornito; da validare su altri scansioni
MIN_RATIO = 1.35
RENDER_SCALE = 1.22


@dataclass
class Segmento:
    categoria: str
    da: int  # pagina 1-based inclusiva
    a: int  # pagina 1-based inclusiva
    filename: str = ""
    punteggio: int = 0
    previsto: int | None = None
    verificare: bool = False
    note: list[str] = field(default_factory=list)

    @property
    def pagine(self) -> int:
        return self.a - self.da + 1


class Riconoscitore:
    def __init__(self, references: Path):
        self.references = Path(references)
        self.orb = cv2.ORB_create(nfeatures=1800, scaleFactor=1.15,
                                   fastThreshold=10, edgeThreshold=9)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        self.templates: list[tuple[str, int, list, np.ndarray]] = []
        for title, fname, _ in REFS:
            pdf = self.references / fname
            if not pdf.is_file():
                raise FileNotFoundError(f"Manca il documento di riferimento: {pdf}")
            with fitz.open(pdf) as doc:
                if doc.page_count < 1:
                    raise ValueError(f"Modello senza pagine: {pdf}")
                keypoints, descriptors = self._features(doc[0])
                if descriptors is None or len(keypoints) < 30:
                    raise ValueError(f"Impossibile creare impronta: {pdf}")
                self.templates.append((title, doc.page_count, keypoints, descriptors))

    def _features(self, page):
        pix = page.get_pixmap(matrix=fitz.Matrix(RENDER_SCALE, RENDER_SCALE),
                              colorspace=fitz.csGRAY, alpha=False)
        frame = np.frombuffer(pix.samples, np.uint8).reshape((pix.height, pix.width))
        return self.orb.detectAndCompute(frame, None)

    def _inliers(self, kp, desc, ref_kp, ref_desc):
        if desc is None or len(desc) < 8:
            return 0
        # Similarita' dei dettagli grafici, verificata in geometria, non solo per parola.
        pairs = self.matcher.knnMatch(desc, ref_desc, k=2)
        good = [a for a, b in pairs if a.distance < 0.77 * b.distance]
        if len(good) < 8:
            return 0
        a = np.float32([kp[m.queryIdx].pt for m in good])
        b = np.float32([ref_kp[m.trainIdx].pt for m in good])
        _, mask = cv2.estimateAffinePartial2D(
            a, b, method=cv2.RANSAC, ransacReprojThreshold=4, maxIters=800
        )
        return int(mask.sum()) if mask is not None else 0

    def analizza(self, pdf: Path, progress=None) -> list[Segmento]:
        input_path = Path(pdf)
        if not input_path.is_file():
            raise FileNotFoundError(input_path)
        starts: list[tuple[int, str, int, int]] = []
        with fitz.open(input_path) as doc:
            if doc.needs_pass:
                raise ValueError("PDF protetto da password")
            n = doc.page_count
            if n == 0:
                raise ValueError("PDF vuoto")
            for pos in range(n):
                keypoints, descriptors = self._features(doc[pos])
                ranked = sorted(((self._inliers(keypoints, descriptors, rk, rd), title, expected)
                                 for title, expected, rk, rd in self.templates), reverse=True)
                best, title, expected = ranked[0]
                second = ranked[1][0]
                # Se il modello risulta troppo simile ad un altro, non si forza una divisione.
                if best >= MIN_INLIER and best >= max(second * MIN_RATIO, second + 28):
                    starts.append((pos + 1, title, expected, best))
                if progress:
                    progress(pos + 1, n)

        # I confini vengono ricavati dalle pagine iniziali; la dimensione del modello
        # impedisce di includere automaticamente un allegato estraneo.
        out: list[Segmento] = []
        cursor = 1
        for idx, (start, title, expected, score) in enumerate(starts):
            if start < cursor:
                # Evita falsi inizi al centro di un documento gia' individuato.
                continue
            if cursor < start:
                out.append(Segmento("Documento non riconosciuto", cursor, start - 1,
                                    verificare=True,
                                    note=["Documento fuori catalogo: verificare il contenuto"]))
            next_start = starts[idx+1][0] if idx+1 < len(starts) else n + 1
            normal_end = start + expected - 1
            end = min(normal_end, next_start - 1, n)
            seg = Segmento(title, start, end, punteggio=score, previsto=expected)
            if seg.pagine != expected:
                seg.verificare = True
                seg.note.append(f"Il modello prevede {expected} pagine, ma il gruppo ne contiene {seg.pagine}")
            elif score < 160:
                seg.verificare = True
                seg.note.append("Riconoscimento iniziale meno netto: verificare le pagine")
            out.append(seg)
            cursor = end + 1
        if cursor <= n:
            out.append(Segmento("Documento non riconosciuto", cursor, n,
                                verificare=True,
                                note=["Documento fuori catalogo o pagine aggiuntive: verificare"]))
        # In rari casi starts vuoto: tutti i fogli diventano gruppo ignoto.
        if not out:
            out = [Segmento("Documento non riconosciuto", 1, n, verificare=True,
                            note=["Nessuna delle quattro pagine iniziali e' stata identificata"])]
        # Chiudi buchi o duplicazioni: mai eliminare pagine o lasciare pagine non attribuite.
        pages = [i for s in out for i in range(s.da, s.a + 1)]
        if pages != list(range(1, n + 1)):
            raise RuntimeError("Controllo interno non superato: pagine non contigue")
        return out



def verifica_segmenti(segments: list[Segmento], pagine_totali: int) -> None:
    if not segments:
        raise ValueError("Non ci sono gruppi da esportare")
    coverage = [n for seg in segments for n in range(seg.da, seg.a + 1)]
    if coverage != list(range(1, pagine_totali + 1)):
        raise ValueError("Intervalli non validi: controlla che tutte le pagine siano presenti una sola volta")
    for seg in segments:
        if seg.categoria not in CATEGORIE:
            raise ValueError("Categoria non valida: " + seg.categoria)


CATEGORIE = ("Documento non riconosciuto", *(name for name, _, _ in REFS))


def dividi_al_foglio(segments: list[Segmento], pagina: int) -> list[Segmento]:
    """Split prima del numero indicato (pagina 1-based). Il gruppo destro e' ignoto."""
    new = [Segmento(**vars(s) | {"note": list(s.note)}) for s in segments]
    for i, seg in enumerate(new):
        if seg.da < pagina <= seg.a:
            right = Segmento("Documento non riconosciuto", pagina, seg.a, verificare=True,
                             note=["Separazione manuale: assegnare categoria e verificare pagine"])
            seg.a = pagina - 1
            seg.verificare = True
            seg.note.append("Intervallo modificato manualmente")
            new.insert(i + 1, right)
            return new
    raise ValueError("La pagina di divisione deve essere interna a uno dei gruppi")


def unisci_successivo(segments: list[Segmento], index: int) -> list[Segmento]:
    if index < 0 or index >= len(segments) - 1:
        raise ValueError("Seleziona un documento che abbia un gruppo successivo")
    new = [Segmento(**vars(s) | {"note": list(s.note)}) for s in segments]
    left, right = new[index], new[index + 1]
    left.a = right.a
    if left.categoria != right.categoria:
        left.categoria = "Documento non riconosciuto"
    left.verificare = True
    left.previsto = None
    left.note = ["Unione manuale: controllare la categoria e le pagine"]
    del new[index + 1]
    return new


def sposta_confine(segments: list[Segmento], index: int, ultima_pagina: int) -> list[Segmento]:
    """Sposta il confine tra gruppo selezionato e il successivo."""
    if index < 0 or index >= len(segments) - 1:
        raise ValueError("Seleziona un gruppo con un documento successivo")
    new = [Segmento(**vars(s) | {"note": list(s.note)}) for s in segments]
    left, right = new[index], new[index + 1]
    if not (left.da <= ultima_pagina < right.a):
        raise ValueError(f"Il confine deve essere tra la pagina {left.da} e la {right.a - 1}")
    left.a = ultima_pagina
    right.da = ultima_pagina + 1
    for seg in (left, right):
        seg.verificare = True
        seg.note.append("Confine modificato manualmente: verificare")
    return new


def cambia_categoria(segments: list[Segmento], index: int, category: str) -> None:
    if category not in CATEGORIE:
        raise ValueError("Categoria non prevista")
    seg = segments[index]
    seg.categoria = category
    seg.verificare = True
    seg.previsto = None  # nel caso di assegnazione manuale non si assume un numero fisso
    seg.note = ["Categoria assegnata o modificata manualmente: controllare il documento"]


def esporta_moduli(pdf: Path, segments: list[Segmento], destination: Path, *,
                    zip_enabled: bool = True, csv_enabled: bool = True,
                    progress=None) -> tuple[Path, Path | None]:
    """Salva una copia di ogni gruppo in una cartella nuova. Mai alterare il PDF iniziale."""
    source = Path(pdf)
    destination = Path(destination)
    if not destination.is_dir():
        raise ValueError("La cartella di destinazione non esiste")
    with fitz.open(source) as doc:
        if doc.needs_pass:
            raise ValueError("Il PDF e' protetto da password")
        verifica_segmenti(segments, doc.page_count)
        from motore_pdf import _unused_folder  # stessa politica anti-sovrascrittura degli avvisi
        target = _unused_folder(destination, source.stem + "_moduli_suddivisi")
        scratch = Path(tempfile.mkdtemp(prefix="._dividipdf_moduli_", dir=destination))
        output_dir = scratch / "pdf"
        output_dir.mkdir()
        zipped = None
        try:
            for i, seg in enumerate(segments, 1):
                stem = next((slug for title, _, slug in REFS if title == seg.categoria), "Documento_non_riconosciuto")
                filename = f"{i:02d}_{stem}_p{seg.da:02d}-{seg.a:02d}.pdf"
                seg.filename = filename
                with fitz.open() as out:
                    out.insert_pdf(doc, from_page=seg.da - 1, to_page=seg.a - 1, links=True, annots=True)
                    out.save(output_dir / filename, garbage=3, deflate=True)
                if progress:
                    progress(i, len(segments))
            if csv_enabled:
                with (output_dir / "indice_documenti.csv").open("w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f, delimiter=";")
                    writer.writerow(["pagina_iniziale", "pagina_finale", "tipo_documento", "file", "numero_pagine", "verificare", "note"])
                    for seg in segments:
                        writer.writerow([seg.da, seg.a, seg.categoria, seg.filename,
                                         seg.pagine, "SI" if seg.verificare else "NO", " | ".join(seg.note)])
            if zip_enabled:
                ztemp = scratch / "moduli.zip"
                with ZipFile(ztemp, "w", ZIP_DEFLATED) as z:
                    for file in sorted(output_dir.iterdir()):
                        z.write(file, arcname=file.name)
            output_dir.rename(target)
            if zip_enabled:
                zipped = target.with_suffix(".zip")
                ztemp.replace(zipped)
            return target, zipped
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
