"""Assinador em lote de PDFs usando o motor standalone de assinador_pdf_python.

Localiza automaticamente o nome do assinante nos PDFs da pasta informada,
calcula a caixa de assinatura acima da linha correspondente, solicita a senha
do .p12 via getpass (sem expor em CLI/logs), assina em <dir>/Assinados/ e
valida com verify().
"""
import argparse
import getpass
import glob
import os
import sys

import pymupdf

STANDALONE_DIR = r"C:\fontes\assinador_pdf_python\standalone"
sys.path.insert(0, STANDALONE_DIR)
from assinador_pdf import SignError, sign_marks, verify  # noqa: E402


def find_signature_marks(pdf_path: str, signer_name: str) -> list[dict]:
    """Encontra a última ocorrência do nome do assinante e posiciona a caixa acima."""
    marks = []
    with pymupdf.open(pdf_path) as doc:
        for idx, page in enumerate(doc, start=1):
            hits = page.search_for(signer_name)
            if not hits:
                continue
            # Usa a última ocorrência na página (bloco de assinatura costuma vir após o texto)
            r = hits[-1]
            cx = (r.x0 + r.x1) / 2.0
            x0 = max(20.0, cx - 105.0)
            x1 = min(page.rect.width - 20.0, cx + 105.0)
            y1 = max(20.0, r.y0 - 27.0)
            y0 = max(10.0, y1 - 44.0)
            marks.append({"page": idx, "rect": (x0, y0, x1, y1)})
    # Se o nome aparecer em mais de uma página (ex.: qualificação pág. 1 e assinatura pág. 2),
    # mantém apenas a última página onde o nome foi encontrado.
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

    if args.files:
        pdfs = [os.path.join(args.dir, f) for f in args.files]
    else:
        pdfs = sorted(glob.glob(os.path.join(args.dir, "*.pdf")))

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
                sign_marks(
                    src,
                    out,
                    marks,
                    args.p12,
                    pwd,
                    reason=args.reason,
                    location=args.location,
                )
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
