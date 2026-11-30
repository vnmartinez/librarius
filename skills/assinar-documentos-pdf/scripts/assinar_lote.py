"""Assinador PAdES em lote para PDFs (autossuficiente via PyMuPDF + pyHanko).

Localiza automaticamente o nome do assinante nos PDFs da pasta informada,
calcula a caixa de assinatura acima da linha correspondente, solicita a senha
do .p12/.pfx via getpass (sem expor em CLI/logs), assina em <dir>/Assinados/ e
valida com verify().
"""
import argparse
import getpass
import glob
import io
import os
import sys

try:
    import pymupdf as fitz
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign import fields, signers
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko.stamp import TextStampStyle
    from pyhanko_certvalidator import ValidationContext
except ImportError as exc:
    print(
        f"Dependência ausente ({exc}). Instale com:\n"
        "  pip install pymupdf pyhanko pyhanko-certvalidator",
        file=sys.stderr,
    )
    raise SystemExit(1)


class SignError(Exception):
    pass


def _pdf_boxes(path: str, marks: list[dict]) -> list[tuple[int, tuple[float, float, float, float]]]:
    """Converte as marcas (pt visíveis, origem no topo) para caixas no espaço do PDF."""
    out = []
    with fitz.open(path) as doc:
        for m in marks:
            p = doc[m["page"] - 1]
            c = (fitz.Rect(m["rect"]) * p.derotation_matrix).normalize()
            cb, top = p.cropbox, p.mediabox.y1
            box = (c.x0 + cb.x0, top - (c.y1 + cb.y0), c.x1 + cb.x0, top - (c.y0 + cb.y0))
            out.append((m["page"] - 1, box))
    return out


def sign_marks(
    src: str,
    out: str,
    marks: list[dict],
    pfx: str,
    password: str,
    reason: str = "",
    location: str = "",
) -> int:
    """Assina cada marca incrementalmente (PAdES) e grava em `out` ao final."""
    try:
        signer = signers.SimpleSigner.load_pkcs12(pfx, passphrase=password.encode("utf-8"))
    except Exception:
        signer = None
    if signer is None:
        raise SignError("Senha do certificado incorreta ou arquivo .p12/.pfx inválido.")

    text = "Assinado digitalmente por %(signer)s\nData: %(ts)s"
    if reason:
        text += "\nMotivo: " + reason.replace("%", "%%")
    if location:
        text += "\nLocal: " + location.replace("%", "%%")

    style = TextStampStyle(stamp_text=text)
    boxes = _pdf_boxes(src, sorted(marks, key=lambda m: m["page"]))
    with open(src, "rb") as f:
        data = f.read()

    try:
        for on_page, box in boxes:
            w = IncrementalPdfFileWriter(io.BytesIO(data), strict=False)
            used = {name for name, _, _ in fields.enumerate_sig_fields(w.prev)}
            n = 1
            while f"Assinatura{n}" in used:
                n += 1
            name = f"Assinatura{n}"
            meta = signers.PdfSignatureMetadata(
                field_name=name,
                reason=reason or None,
                location=location or None,
                subfilter=fields.SigSeedSubFilter.PADES,
            )
            pdf_signer = signers.PdfSigner(
                meta,
                signer,
                stamp_style=style,
                new_field_spec=fields.SigFieldSpec(name, on_page=on_page, box=box),
            )
            data = pdf_signer.sign_pdf(w, output=io.BytesIO()).getvalue()
    except SignError:
        raise
    except Exception as exc:
        raise SignError(f"Falha ao assinar: {exc}") from exc

    with open(out, "wb") as f:
        f.write(data)
    return len(boxes)


def verify(path: str) -> list[dict]:
    """Verifica integridade e assinatura criptográfica de cada campo no PDF."""
    res = []
    with open(path, "rb") as f:
        reader = PdfFileReader(f, strict=False)
        for sig in reader.embedded_signatures:
            st = validate_pdf_signature(sig, ValidationContext(allow_fetching=False))
            res.append(
                {
                    "field": sig.field_name,
                    "signer": st.signing_cert.subject.human_friendly,
                    "intact": bool(st.intact),
                    "valid": bool(st.valid),
                }
            )
    return res


def find_signature_marks(pdf_path: str, signer_name: str) -> list[dict]:
    """Encontra a última ocorrência do nome do assinante e posiciona a caixa acima."""
    marks = []
    with fitz.open(pdf_path) as doc:
        for idx, page in enumerate(doc, start=1):
            hits = page.search_for(signer_name)
            if not hits:
                continue
            r = hits[-1]
            cx = (r.x0 + r.x1) / 2.0
            x0 = max(20.0, cx - 105.0)
            x1 = min(page.rect.width - 20.0, cx + 105.0)
            y1 = max(20.0, r.y0 - 27.0)
            y0 = max(10.0, y1 - 44.0)
            marks.append({"page": idx, "rect": (x0, y0, x1, y1)})
    return [marks[-1]] if marks else []


def main() -> int:
    parser = argparse.ArgumentParser(description="Assina PDFs em lote com certificado .p12/.pfx")
    parser.add_argument("--dir", required=True, help="Pasta contendo os PDFs a assinar")
    parser.add_argument("--p12", required=True, help="Caminho do certificado .p12 ou .pfx")
    parser.add_argument("--signer", required=True, help="Nome exato impresso abaixo da linha de assinatura")
    parser.add_argument("--reason", default="Assinatura digital de documento", help="Motivo da assinatura")
    parser.add_argument("--location", default="Rio Verde - GO", help="Local da assinatura")
    parser.add_argument("--files", nargs="*", help="Nomes específicos de PDFs (opcional)")
    args = parser.parse_args()

    out_dir = os.path.join(args.dir, "Assinados")
    os.makedirs(out_dir, exist_ok=True)

    pdfs = [os.path.join(args.dir, f) for f in args.files] if args.files else sorted(glob.glob(os.path.join(args.dir, "*.pdf")))
    jobs = []
    for pdf in pdfs:
        marks = find_signature_marks(pdf, args.signer)
        if marks:
            jobs.append((pdf, marks))
        else:
            print(f"[Ignorado] '{args.signer}' não encontrado em {os.path.basename(pdf)}")

    if not jobs:
        print("Nenhum PDF elegível encontrado para assinatura.")
        return 1

    print(f"=== Assinador Digital ({len(jobs)} arquivo(s)) ===")
    print(f"Certificado: {os.path.basename(args.p12)}")
    print(f"Saída: {out_dir}\n")

    for _ in range(3):
        pwd = getpass.getpass("Digite a senha do certificado .p12/.pfx: ")
        try:
            for src, marks in jobs:
                nome = os.path.basename(src)
                out_name = os.path.splitext(nome)[0] + "_assinado.pdf"
                out = os.path.join(out_dir, out_name)
                print(f"Assinando {nome} (pág. {marks[0]['page']})...")
                sign_marks(src, out, marks, args.p12, pwd, reason=args.reason, location=args.location)
                res = verify(out)
                print(f"  -> Salvo: {out_name} | Verificação: {res}")
            print("\nConcluído com sucesso!")
            break
        except SignError as exc:
            print(f"\nErro: {exc}\n")

    input("\nPressione ENTER para fechar...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
