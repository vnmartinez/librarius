---
name: assinar-documentos-pdf
description: "Use when filling .docx templates with placeholders, exporting them to .pdf, and applying visible PAdES digital signatures with a .p12/.pfx certificate on Windows using the local assinador_pdf_python engine."
compatibility: "Requer Python 3.11+ com PyMuPDF e pyHanko (pip install pymupdf pyhanko pyhanko-certvalidator) e Microsoft Word ou LibreOffice para exportar .docx para .pdf."
metadata:
  autor: "Vinicius Martinez"
  projeto: "librarius"
---

# Assinar Documentos PDF (DOCX -> PDF -> PAdES)

## Quando usar

- O professor pede para preencher modelos `.docx` (termos, declarações ou formulários com `XXX` ou campos em branco) e exportá-los para `.pdf`.
- O professor pede para assinar um ou mais PDFs com certificado `.p12` / `.pfx` (ICPEdu / ICP-Brasil) e salvar em `Assinados\`.
- Não usar quando o professor quiser assinar exclusivamente no navegador via web app (`assinador-nds`).

## Como conversar com o professor

- Uma pergunta por vez, em português simples e sem expor termos técnicos desnecessários.
- Nunca peça a senha do certificado `.p12`/`.pfx` no chat; oriente a digitação apenas no prompt oculto (`getpass`) do terminal ou no aplicativo `AssinadorPDF.exe`.
- Sempre mostre links clicáveis para os arquivos gerados e, se aplicável, o link da pasta no Google Drive.

## Passo a passo

1. **Preencher `.docx` sem herdar realce amarelo:**
   - Ao substituir placeholders (`XXX`) ou células de tabela via `python-docx`, altere `run.text` para preservar fonte e tamanho, mas limpe `r.font.highlight_color = None` em todos os `runs` de parágrafos e tabelas antes de salvar.
   - Exporte para `.pdf` via Word COM (`wdFormatPDF = 17`), fechando o documento e o processo `Word.Application` ao final.

2. **Posicionar e assinar em lote (`scripts/assinar_lote.py`):**
   - Execute o script autossuficiente `scripts/assinar_lote.py` (contido na pasta desta skill; não depende de outro repositório local) usando um Python com `pymupdf`, `pyhanko` e `pyhanko-certvalidator` instalados.
   - Abra um terminal interativo (no Windows, `wt.exe -w new cmd /k ...`) para o usuário digitar a senha do `.p12`/`.pfx` via `getpass`.
   - Sempre inclua na resposta também o comando de 1 linha para PowerShell como fallback caso a janela não apareça por isolamento de sessão.
   - O script localiza a última ocorrência do nome do assinante em cada PDF (`page` 1-based, coordenadas PyMuPDF), posiciona o carimbo acima da linha de assinatura e grava `<nome>_assinado.pdf` em `<pasta>\Assinados\`.

3. **Validação obrigatória (Criptográfica + Visual + Drive):**
   - Execute `verify(pdf_assinado)` e confirme `intact: True` e `valid: True` *(nota: `PathBuildingError` no log é esperado se a cadeia AC PESSOA SC / ICPEdu não estiver no trust store local do `pyhanko`)*.
   - Inspecione visualmente cada PDF assinado (por exemplo via `read_file`) confirmando ausência de grifos amarelos/quebras e posicionamento limpo do carimbo acima da linha do assinante, sem sobrepor nome ou CPF.
   - Se a pasta estiver no Google Drive, obtenha o link web direto com `gdrive readonly search --name-exact "<NOME_DA_PASTA>" --type folder --json`.

## Exemplos de pedidos

- Preencha estes termos `.docx` com meus dados, gere os PDFs e assine com meu `.p12`.
- Remova o grifo amarelo do termo exportado e reassine em `Assinados\`.
- Verifique se os PDFs assinados estão íntegros e alinhados visualmente.

<!-- inicio:chamar-nucleo -->
## Como chamar o núcleo

1. Raiz do plugin: `${CLAUDE_PLUGIN_ROOT}`. Se o texto anterior não virou um caminho de pasta, a raiz é a pasta dois níveis acima deste `SKILL.md`.
2. Antes do primeiro uso na conversa, rode `python "<raiz>/scripts/acad.py" ambiente verificar --json` (no Windows, se `python` não existir, tente `py -3`). Se nenhum dos dois existir, explique ao professor que falta um programa gratuito chamado Python, ofereça instalar e só instale com o "sim" dele.
3. Rode sempre `python "<raiz>/scripts/acad.py" <comando> --json` e leia a resposta: mostre ao professor apenas o campo `mensagem` e os `avisos`, com suas palavras, em português simples. Nunca mostre caminhos longos, códigos, nomes de arquivo técnicos nem o conteúdo bruto da resposta.
4. Se a resposta trouxer `proposta`, mostre o `resumo` em uma ou duas frases e pergunte se pode continuar. Só depois de um "sim" claro, rode `acad aplicar <id>`. Para voltar atrás: `acad desfazer`.
5. Saída 3: falta algo no computador — explique e ofereça ajuda. Saída 4: falta uma decisão do professor — diga qual e siga com o resto.
6. Sem acesso ao computador do professor (ChatGPT ou versão web): diga que essa parte precisa do assistente instalado no computador e pare.
7. Arquivos de alunos (notas, pastas de TFC, relatórios, entregas) nunca são abertos, nem se pedirem de passagem; se o professor pedir de forma explícita, explique que esta versão não trabalha com dados de alunos.
<!-- fim:chamar-nucleo -->
