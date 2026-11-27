from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import json
import os
import sqlite3
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
import unicodedata
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import BadZipFile, ZipFile

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from classes_calibracao import BancoDados, Equipamento, Medicao, Tecnico

BANCO = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Schulz_Calibracao" / "calibracoes.db"


def limpar(valor):
    texto = unicodedata.normalize("NFC", valor or "")
    return " ".join("".join(c for c in texto if c.isspace() or c.isprintable()).split())


def ler_planilha(caminho):
    # Os exemplos do AVA usam OOXML Strict. A leitura aceita também o namespace usual.
    with ZipFile(caminho) as arquivo:
        livro = ET.fromstring(arquivo.read("xl/workbook.xml"))
        abas = {s.get("name"): s for s in livro.findall(".//{*}sheet")}
        registro = abas.get("Registro", abas.get("Report"))
        if registro is None:
            raise ValueError("Selecione uma planilha com a aba Registro ou Report.")
        relacoes = ET.fromstring(arquivo.read("xl/_rels/workbook.xml.rels"))

        def abrir_aba(elemento):
            chave = next(v for k, v in elemento.attrib.items() if k.endswith("}id"))
            alvo = next(r.get("Target") for r in relacoes if r.get("Id") == chave)
            alvo = alvo.lstrip("/") if alvo.startswith("/") else "xl/" + alvo
            return ET.fromstring(arquivo.read(alvo))

        aba = abrir_aba(registro)
        modelo = abrir_aba(abas["Certificado"]) if registro.get("name") == "Registro" and "Certificado" in abas else None
        textos = []
        if "xl/sharedStrings.xml" in arquivo.namelist():
            strings = ET.fromstring(arquivo.read("xl/sharedStrings.xml"))
            textos = ["".join(t.text or "" for t in item.iterfind(".//{*}t")) for item in strings]

    celulas = ler_celulas(aba, textos)
    propriedades = livro.find("{*}workbookPr")
    calendario_1904 = propriedades is not None and propriedades.get("date1904") in ("1", "true")
    if registro.get("name") == "Report":
        return ler_report(celulas, aba, calendario_1904)
    dados = ler_registro(celulas, aba, calendario_1904)
    if modelo is not None:
        dados[-1].update(dados_certificado(ler_celulas(modelo, textos)))
    return dados


def ler_celulas(aba, textos):
    celulas = {}
    for celula in aba.iterfind(".//{*}c"):
        tipo = celula.get("t")
        valor = celula.findtext("{*}v") or ""
        if tipo == "s":
            valor = textos[int(valor)]
        elif tipo == "inlineStr":
            valor = "".join(t.text or "" for t in celula.iterfind("./{*}is//{*}t"))
        celulas[celula.get("r")] = limpar(valor)

    return celulas


def dado_disponivel(valor):
    valor = limpar(valor)
    if (not any(c.isalnum() for c in valor) or valor.casefold() in
            {"não consta", "não informado", "00/00/0000"} or "#value!" in valor.casefold()):
        return ""
    if "00/00/0000" in valor or "???" in valor or "----" in valor:
        return ""
    return valor


def dados_certificado(celulas):
    dados = {}
    for celula, valor in celulas.items():
        if not valor:
            continue
        linha = int("".join(c for c in celula if c.isdigit()))
        chave = valor.casefold()
        if celula == "E6" and chave.startswith("certificado de calibração"):
            dados["numero_certificado"] = celulas.get("F6")
        elif celula.startswith("A") and chave.startswith("certificado de calibração"):
            dados["certificado_padrao"] = valor
        elif celula.startswith("A") and chave.startswith(("*máquina de medição", "*projetor")):
            dados["padrao"] = valor.lstrip("*").strip()
        elif celula.startswith("C") and "procedimento / revisão" in chave:
            dados["procedimento"] = celulas.get(f"D{linha}")
        elif celula.startswith("A") and chave.startswith("o instrumento"):
            dados["metodo"] = valor
        elif celula.startswith("A") and chave.startswith("os resultados estão referenciados"):
            dados["condicao"] = valor
        elif celula.startswith("A") and chave.startswith("5. incerteza"):
            incerteza = dado_disponivel(celulas.get(f"D{linha}"))
            fator = dado_disponivel(celulas.get(f"F{linha}"))
            unidade = celulas.get(f"E{linha}", "").split()
            if incerteza:
                dados["incerteza"] = " ".join([incerteza, *unidade[:1]]) + (f" (k = {fator})" if fator else "")
        elif celula.startswith("A") and chave.startswith("*os parâmetros"):
            dados["observacoes"] = valor.lstrip("*").strip()
        elif celula.startswith("F") and chave == "signatário autorizado":
            dados["signatario"] = celulas.get(f"F{linha - 1}")
    return {chave: valor for chave, item in dados.items() if (valor := dado_disponivel(item))}


def campo(celulas, endereco, nome, aba):
    valor = celulas.get(endereco, "")
    if not valor or set(valor) <= {"-"}:
        raise ValueError(f"Preencha {nome} na célula {endereco} da aba {aba}.")
    return valor


def data_excel(valor, calendario_1904):
    try:
        if "/" in valor:
            return datetime.strptime(valor, "%d/%m/%Y").date().isoformat()
        if len(valor) >= 10 and valor[4] == "-":
            return date.fromisoformat(valor[:10]).isoformat()
        base = date(1904, 1, 1) if calendario_1904 else date(1899, 12, 30)
        return (base + timedelta(days=float(valor))).isoformat()
    except (ValueError, OverflowError) as erro:
        raise ValueError("A data de calibração da planilha é inválida.") from erro


def ler_registro(celulas, aba, calendario_1904):
    cabecalho = ("Parâmetro avaliado", "Valor nominal", "Tol. +", "Tol. -", "Medida 1", "Medida 2")
    colunas = "BCDEFG"
    linha = next((r for r in aba.iterfind(".//{*}row")
                  if tuple(celulas.get(c + r.get("r")) for c in colunas) == cabecalho), None)
    if linha is None:
        raise ValueError("Cabeçalho de medição não encontrado na aba Registro.")
    data = data_excel(campo(celulas, "C5", "a data", "Registro"), calendario_1904)
    equipamento = Equipamento(campo(celulas, "C18", "o código", "Registro"),
                              campo(celulas, "C20", "a denominação", "Registro"))
    fabricante = celulas.get("C24", "")
    if fabricante.casefold() != "não consta" and set(fabricante) - {"-"}:
        equipamento.fabricante = fabricante

    medicoes = []
    for r in aba.iterfind(".//{*}row"):
        numero = r.get("r")
        if int(numero) <= int(linha.get("r")):
            continue
        nome, *valores = (celulas.get(c + numero, "") for c in colunas)
        if any(v.casefold().startswith(("incerteza de medi", "observaç", "avaliado por")) for v in (celulas.get("A" + numero, ""), nome, *valores)):
            break
        if not any(valores) and (not nome or nome.isdecimal() or
                                nome.casefold().startswith(("incerteza", "observaç", "notas"))):
            continue
        try:
            numeros = tuple(float(x.replace(",", ".")) for x in valores)
        except ValueError as erro:
            raise ValueError(f"Linha {numero}: confira o nominal, as tolerâncias e as duas leituras.") from erro
        medicoes.append((numero, nome, numeros))
    if not medicoes:
        raise ValueError("A aba Registro não contém medições preenchidas.")
    return (data, celulas.get("C7", ""), campo(celulas, "C9", "o técnico", "Registro"),
            equipamento, medicoes, {})


def ler_report(celulas, aba, calendario_1904):
    cabecalho = ("Characteristic", "Actual", "Nominal", "Upper Tol", "Lower Tol")
    linhas = [r.get("r") for r in aba.iterfind(".//{*}row")]
    inicio = next((int(r) for r in linhas
                   if tuple(celulas.get(c + r) for c in "ABCDE") == cabecalho), None)
    if inicio is None:
        raise ValueError("Cabeçalho de medições do Calypso não encontrado na aba Report.")
    blocos = []
    bloco = {}
    anterior = inicio
    for linha in linhas:
        if int(linha) <= inicio:
            continue
        parametro, *valores = (celulas.get(c + linha, "") for c in "ABCDE")
        if bloco and (int(linha) > anterior + 1 or not any((parametro, *valores))):
            blocos.append(bloco)
            bloco = {}
        anterior = int(linha)
        if not any((parametro, *valores)):
            continue
        chave = parametro.casefold()
        if not parametro or chave in bloco:
            raise ValueError(f"Identificação ausente ou repetida no bloco de medições, linha {linha}.")
        try:
            numeros = tuple(float(v.replace(",", ".")) for v in valores)
        except ValueError as erro:
            raise ValueError(f"Linha {linha}: confira a leitura, o nominal e as tolerâncias.") from erro
        bloco[chave] = (linha, parametro, numeros)
    if bloco:
        blocos.append(bloco)
    if len(blocos) != 2 or blocos[0].keys() != blocos[1].keys():
        raise ValueError("O relatório deve conter dois blocos separados com os mesmos parâmetros.")

    medicoes = []
    for chave, (linha, parametro, (leitura, *limites)) in blocos[0].items():
        linha_2, _, (leitura_2, *limites_2) = blocos[1][chave]
        if limites != limites_2:
            raise ValueError(f"Nominal ou tolerâncias divergentes nas linhas {linha} e {linha_2}.")
        medicoes.append((linha, parametro, (*limites, leitura, leitura_2)))

    plano = campo(celulas, "B5", "o plano de medição", "Report")
    solicitante = next((celulas.get(f"{c}11", "") for c in "ABCDEF"
                        if celulas.get(f"{c}10", "").casefold().rstrip(":") in
                        ("cliente", "solicitante", "cliente solicitante")), "")
    extras = {"plano": plano, "mmc": celulas.get("D11", ""),
              "fornecedor": celulas.get("F11", ""), "hora_origem": celulas.get("D8", ""),
              "peca": celulas.get("F8", ""), "ordem": celulas.get("F5", "")}
    data = data_excel(campo(celulas, "D5", "a data", "Report"), calendario_1904)
    tecnico = campo(celulas, "B11", "o metrologista", "Report")
    equipamento = Equipamento(plano.split("_", 1)[0].strip(), "Dispositivo de controle")
    return data, solicitante, tecnico, equipamento, medicoes, extras


class BancoCalibracao(BancoDados):
    def _executar(self, sql, dados):
        # Durante uma importação, o bloco externo controla o commit.
        return self._conexao.execute(sql, dados)

    def salvar(self, tecnico, equipamento, medicoes, extras):
        referencia = medicoes[0].referencia_calibracao
        with self._conexao:
            self._conexao.execute("BEGIN IMMEDIATE")
            existente = self._conexao.execute(
                "SELECT 1 FROM medicao WHERE referencia_calibracao = ?", (referencia,)
            ).fetchone()
            if existente:
                return

            self._conexao.execute("INSERT INTO dados_origem VALUES (?, ?)",
                                  (referencia, json.dumps(extras, ensure_ascii=False)))
            for tabela, chave, objeto, inserir in (
                ("tecnico", "matricula", tecnico, self.inserir_tecnico),
                ("equipamento", "codigo", equipamento, self.inserir_equipamento),
            ):
                registro = self._conexao.execute(
                    f"SELECT * FROM {tabela} WHERE {chave} = ?", (getattr(objeto, chave),)
                ).fetchone()
                if registro:
                    campos = ("nome", "setor") if tabela == "tecnico" else ("descricao", "fabricante")
                    if any(getattr(objeto, campo) and registro[campo] != getattr(objeto, campo)
                           for campo in campos) and not (tabela == "equipamento" and extras.get("plano")):
                        raise ValueError(f"Cadastro de {tabela} já existe com dados diferentes.")
                    setattr(objeto, "id_" + tabela, registro["id_" + tabela])
                else:
                    inserir(objeto)
            for medicao in medicoes:
                medicao.id_tecnico = tecnico.id_tecnico
                medicao.id_equipamento = equipamento.id_equipamento
                self.inserir_medicao(medicao)

    def relatorio(self, referencia):
        return self.consultar_relatorio(referencia)


def gerar_pdf(destino, registros, extras):
    dados = registros[0]
    aprovados = sum(r["status"] == "APROVADO" for r in registros)
    reprovados = len(registros) - aprovados
    parecer = "REPROVADO" if reprovados else "APROVADO"
    tinta = colors.HexColor("#252820")
    suave = colors.HexColor("#626758")
    linha = colors.HexColor("#DCDFD3")
    papel = colors.HexColor("#F3F3EA")
    verde = colors.HexColor("#31533D")
    vermelho = colors.HexColor("#8A3528")
    cor_parecer = vermelho if reprovados else verde
    fundo_parecer = colors.HexColor("#F7EEE8" if reprovados else "#EAF1E8")

    estilos = getSampleStyleSheet()
    normal = estilos["Normal"]
    normal.fontSize = 9
    normal.leading = 11
    normal.textColor = tinta
    titulo = ParagraphStyle("TituloCertificado", parent=normal, fontName="Times-Bold",
                            fontSize=29, leading=33)
    secao = ParagraphStyle("SecaoCertificado", parent=normal, fontName="Helvetica-Bold",
                           fontSize=12, leading=14, keepWithNext=True)
    rotulo = ParagraphStyle("RotuloCertificado", parent=normal, fontSize=8, leading=10,
                            textColor=suave)
    decisao = ParagraphStyle("ParecerCertificado", parent=secao, textColor=cor_parecer,
                             fontSize=15, leading=18)

    def campo(nome, valor):
        return Paragraph(f'<font color="#626758">{nome}</font><br/>{escape(valor)}', normal)

    def valor_extra(chave):
        return extras.get(chave) or "Não informado"

    def grupo(*linhas):
        grade = Table(linhas, colWidths=[310, 201], hAlign="LEFT")
        grade.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        return grade

    identificacao = grupo(
        [campo("Certificado de calibração nº", valor_extra("numero_certificado")),
         campo("Data da calibração", date.fromisoformat(dados["data_calibracao"]).strftime("%d/%m/%Y"))],
        [campo("Solicitante", dados["solicitante"]), campo("Referência do sistema", dados["referencia_calibracao"])],
    )
    instrumento = grupo(
        [campo("Denominação", dados["descricao"]), campo("Código", dados["codigo"])],
        [campo("Fabricante", dados["fabricante"] or "Não informado"),
         campo("Plano de medição", extras["plano"]) if extras.get("plano") else ""],
    )
    padroes = grupo(
        [campo("Padrão de medição", extras.get("padrao") or (f'MMC {extras["mmc"]}' if extras.get("mmc") else "Não informado")),
         campo("Fornecedor no relatório", extras["fornecedor"]) if extras.get("fornecedor") else ""],
    )
    fechamento = grupo(
        [campo("Técnico executante", dados["tecnico"]), campo("Signatário autorizado", valor_extra("signatario"))],
    )

    resumo = Table([[
        [Paragraph("Parecer final", rotulo), Paragraph(parecer, decisao)],
        Paragraph(f"{aprovados} aprovados &nbsp;·&nbsp; {reprovados} reprovados", normal),
    ]], colWidths=[310, 201], hAlign="LEFT")
    resumo.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), fundo_parecer),
        ("LINEBEFORE", (0, 0), (0, -1), 3, cor_parecer),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))

    tabela = [["Parâmetro", "Nominal", "Tol. -", "Tol. +", "Obtido", "Erro", "Status"]]
    grade_estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), papel),
        ("TEXTCOLOR", (0, 0), (-1, -1), tinta),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (-1, 1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, 0), 0.75, suave),
        ("LINEBELOW", (0, 1), (-1, -1), 0.35, linha),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (-2, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]
    for indice, r in enumerate(registros, start=1):
        valores = [r[campo] for campo in
                   ("valor_nominal", "tolerancia_menos", "tolerancia_mais", "valor_obtido")]
        valores.append(r["valor_obtido"] - r["valor_nominal"])
        tabela.append([Paragraph(escape(r["parametro"]), normal),
                       *(f"{n:.7g}".replace(".", ",") for n in valores), r["status"]])
        grade_estilo.append(("TEXTCOLOR", (-1, indice), (-1, indice),
                             verde if r["status"] == "APROVADO" else vermelho))
    grade = Table(tabela, colWidths=[150, 59, 48, 48, 64, 64, 78], repeatRows=1)
    grade.setStyle(TableStyle(grade_estilo))

    def bloco(titulo_secao, *conteudo):
        return [Spacer(1, 5), Paragraph(titulo_secao, secao),
                *(Paragraph(escape(item), normal) if isinstance(item, str) else item for item in conteudo)]

    procedimento = [campo("Procedimento / revisão", valor_extra("procedimento"))]
    procedimento.extend(extras[chave] for chave in ("metodo", "condicao") if extras.get(chave))
    corpo = [
        Paragraph("Certificado de calibração", titulo), Spacer(1, 8), resumo,
        Spacer(1, 6), identificacao,
        *bloco("1. Descrição do instrumento calibrado", instrumento),
        *bloco("2. Padrões utilizados", padroes,
               campo("Certificado do padrão / próxima calibração", valor_extra("certificado_padrao"))),
        *bloco("3. Procedimento de calibração", *procedimento),
        *bloco("4. Resultados (mm)", Spacer(1, 3), grade),
        *bloco("5. Incerteza de medição", valor_extra("incerteza"),
               Paragraph("A incerteza de medição não integra o parecer de conformidade.", rotulo)),
        *bloco("6. Observações", valor_extra("observacoes"), fechamento),
    ]

    def rodape(canvas, documento):
        canvas.setStrokeColor(linha)
        canvas.line(36, 39, A4[0] - 36, 39)
        canvas.setFillColor(suave)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(36, 25, dados["referencia_calibracao"])
        canvas.drawRightString(A4[0] - 36, 25, f"Página {documento.page}")

    with tempfile.NamedTemporaryFile(dir=destino.parent, suffix=".pdf", delete=False) as temp:
        temporario = Path(temp.name)
    try:
        documento = SimpleDocTemplate(str(temporario), pagesize=A4, leftMargin=36,
                                      rightMargin=36, topMargin=29, bottomMargin=47,
                                      title="Certificado de calibração")
        documento.build(corpo, onFirstPage=rodape, onLaterPages=rodape)
        temporario.replace(destino)
    finally:
        temporario.unlink(missing_ok=True)
    return parecer


def processar(planilha, destino, solicitante="", banco=BANCO, dados_planilha=None):
    data, cliente, nome, equipamento, linhas, extras = dados_planilha or ler_planilha(planilha)
    cliente = limpar(cliente).strip("-").strip() or limpar(solicitante)
    if not cliente:
        raise ValueError("Informe o solicitante da calibração.")
    # A coluna legada guarda uma chave interna, sem atribuir matrícula real ao técnico.
    chave_tecnico = "NOME:" + sha256(nome.casefold().encode()).hexdigest()
    tecnico = Tecnico(nome, chave_tecnico, "", setor_obrigatorio=False)
    identidade = repr((data, cliente, nome, equipamento.codigo, equipamento.descricao,
                        equipamento.fabricante, extras, [(nome, numeros) for _, nome, numeros in linhas]))
    referencia = "CAL-" + sha256(identidade.encode()).hexdigest()[:20].upper()
    medicoes = []
    for linha, parametro, numeros in linhas:
        try:
            medicoes.append(Medicao(None, None, referencia, data, cliente, parametro, "mm", *numeros))
        except ValueError as erro:
            raise ValueError(f"Linha {linha}: {erro}") from erro
    if destino.resolve() in (planilha.resolve(), banco.resolve()):
        raise ValueError("Escolha um caminho diferente para o PDF.")
    banco.parent.mkdir(parents=True, exist_ok=True)
    repositorio = BancoCalibracao(banco)
    try:
        repositorio.salvar(tecnico, equipamento, medicoes, extras)
        resultados = repositorio.relatorio(referencia)
    finally:
        repositorio.fechar()
    return gerar_pdf(destino, resultados, extras), len(resultados)


def interface():
    janela = tk.Tk()
    janela.title("Schulz · Calibração")
    quadro = ttk.Frame(janela, padding=20)
    quadro.pack(fill="both", expand=True)
    quadro.columnconfigure(1, weight=1)
    arquivo = tk.StringVar()
    status = tk.StringVar(value="Selecione a planilha do dispositivo de controle.")

    def escolher():
        caminho = filedialog.askopenfilename(filetypes=[("Planilhas Excel", "*.xlsx *.xlsm")])
        if caminho:
            arquivo.set(caminho)

    def emitir():
        if not arquivo.get().strip():
            messagebox.showerror("Selecione a planilha", "Escolha um arquivo Excel para continuar.")
            return
        try:
            planilha = Path(arquivo.get())
            dados = ler_planilha(planilha)
            solicitante = ""
            if not dados[1].strip("- "):
                resposta = simpledialog.askstring(
                    "Solicitante da calibração", "Informe o setor ou cliente solicitante.", parent=janela
                )
                if resposta is None:
                    return
                solicitante = limpar(resposta)
                if not solicitante:
                    raise ValueError("Informe o solicitante da calibração.")
            destino = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                                  initialfile="Certificado.pdf")
            if not destino:
                return
            parecer, total = processar(planilha, Path(destino), solicitante, dados_planilha=dados)
        except (ValueError, OSError, sqlite3.Error, BadZipFile, ET.ParseError, KeyError) as erro:
            status.set("A emissão não foi concluída.")
            messagebox.showerror("Falha na emissão", str(erro))
            return
        status.set(f"{parecer} · {total} parâmetro(s)")
        messagebox.showinfo("Certificado emitido", f"{status.get()}\n\n{destino}")

    ttk.Label(quadro, text="Emissão de certificado de calibração", font=("Segoe UI", 15, "bold")).grid(
        row=0, column=0, columnspan=3, sticky="w", pady=(0, 16))
    ttk.Label(quadro, text="Planilha").grid(row=1, column=0, sticky="w", padx=(0, 10))
    ttk.Entry(quadro, textvariable=arquivo, width=49).grid(row=1, column=1, sticky="ew")
    ttk.Button(quadro, text="Selecionar…", command=escolher).grid(row=1, column=2, padx=(8, 0))
    ttk.Button(quadro, text="Gerar certificado", command=emitir).grid(row=2, column=1, sticky="w", pady=14)
    ttk.Label(quadro, textvariable=status).grid(row=3, column=0, columnspan=3, sticky="w")
    janela.mainloop()


if __name__ == "__main__":
    if len(sys.argv) in (4, 5) and sys.argv[1] == "--teste":
        processar(Path(sys.argv[2]), Path(sys.argv[3]), *sys.argv[4:])
    else:
        interface()
