# Projeto Aplicado I — Sistema de calibração

SENAI · Grupo 27 · Élcio Hemckmeier e Najuan Loss Guth

O aplicativo importa planilhas de calibração, guarda as medições no SQLite e emite um certificado em PDF com o parecer por parâmetro e o parecer geral.

| Entrega | Arquivos |
|---|---|
| AV01 — Problema e requisitos | [Relatório da AV01](Desafio%201/) |
| AV02 — Banco de dados | [Estrutura](Desafio%202/01_estrutura.md), [dicionário](Desafio%202/02_dicionario.md), [SQL](Desafio%202/03_banco.sql) e [relatório](Desafio%202/04_relatorio.pdf) |
| AV03 — Núcleo em Python e SQLite | [Código, demonstração e documentação](Desafio%203/) |
| AV04 — Aplicativo e certificado | [Código e script de build](Desafio%204/) · [Manual](Desafio%204/08_mvp_final_manual.md) |
| AV05 — Pitch e demonstração | [Apresentação](Desafio%205/09_pitch_schulz.pdf) · [Ficha de entrega](Desafio%205/10_roteiro_pitch_video.pdf) |

## Gerar o executável para Windows

Com Python 3.12, abra o PowerShell na pasta Desafio 4.

```powershell
python -m pip install -r requirements.txt
.\build.ps1
```

O executável é gerado em dist/Schulz_Calibracao.exe. Abra-o, selecione uma planilha com a aba Registro ou o relatório MMC com a aba Report e clique em **Gerar certificado**.
