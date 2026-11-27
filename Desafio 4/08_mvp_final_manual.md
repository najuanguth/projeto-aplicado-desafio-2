# MVP de calibração — AV04

Projeto Aplicado I · SENAI | Grupo 27

Élcio Hemckmeier e Najuan Loss Guth | 30/11/2026

## 1. Arquitetura e fluxo

```text
Excel (Registro ou Report)
        ↓
Leitura e saneamento → Validação e associação das leituras
        ↓
Classes da AV03 → Transação no SQLite → Consulta com JOIN
        ↓
Parecer por parâmetro e parecer geral → Certificado em PDF
```

O módulo `07_gerador_certificado.py` reúne a interface, a ingestão e o PDF. As classes Tecnico, Equipamento, Medicao e BancoDados da AV03 continuam responsáveis pelo domínio e pela persistência. O SQLite relaciona técnico, equipamento e medição e guarda os dados complementares por referência. A importação é transacional. Repetir a mesma entrada com o mesmo solicitante reaproveita a calibração salva.

A aba Registro fornece duas leituras por linha. Na aba Report do Calypso, o aplicativo associa os parâmetros dos dois blocos pelo nome e confere se os valores nominais e as tolerâncias coincidem. O importador normaliza espaços, remove caracteres de controle, interpreta números com ponto ou vírgula e acusa leituras incompletas ou inválidas. O técnico é identificado pelo nome da planilha, sem digitação de matrícula ou setor.

## 2. Manual do usuário

1. Extraia todo o ZIP. Na pasta **Executável**, abra **Schulz_Calibracao.exe**.
2. Clique em **Selecionar…** e escolha `Registro MMC.xlsx` ou a planilha preenchida que contém a aba Registro.
3. Clique em **Gerar certificado**. Se for solicitado, informe o setor ou cliente solicitante. Para reproduzir o exemplo MMC, informe **Usinagem I**.
4. Escolha o local e o nome do PDF. Ao final, a janela exibe o parecer e o total de parâmetros.
5. Abra o PDF e confira a identificação, os resultados e o parecer. Se o aplicativo indicar dados inválidos, corrija a planilha e repita a emissão.

![Guia visual dos controles de seleção e emissão](imagens_manual/interface.png)

O SQLite é gravado em `%LOCALAPPDATA%/Schulz_Calibracao/calibracoes.db`. O PDF fica no local escolhido na emissão.

## 3. Leitura do certificado

O PDF segue as seis seções do template da Schulz e mostra o parecer no topo. A tabela apresenta nominal, tolerâncias, média das duas leituras, erro e status por parâmetro. O limite inferior é o nominal menos o módulo da tolerância inferior, e o superior é o nominal mais a tolerância superior. A comparação inclui os limites e usa a margem de 0,0000001. O parecer geral é APROVADO quando todos os parâmetros passam.

Os campos complementares ausentes são exibidos como “Não informado”. Se a aba Certificado trouxer a incerteza, o PDF a registra na seção correspondente. A incerteza não entra no cálculo do parecer. O nome do signatário pode vir da planilha. A aplicação não aplica assinatura.

![Certificado de exemplo com dados fictícios](imagens_manual/certificado_exemplo.png)

## 4. Geração do executável

No Windows, abra o PowerShell na pasta dos arquivos-fonte e use Python 3.12.

```powershell
python -m pip install -r requirements.txt
.\build.ps1
```

O script utiliza PyInstaller para incluir o código, o SQL e as dependências em `dist/Schulz_Calibracao.exe`. Para operar a versão empacotada, abra o executável pelo Explorer. A evidência de build está junto dos resultados.

## 5. Plano e resultados dos testes

| Caso | Resultado observado |
|---|---|
| Planilha do AVA com aba Registro | 14 parâmetros, 8 aprovados e 6 reprovados. Parecer REPROVADO. |
| Registro MMC.xlsx do AVA, com solicitante Usinagem I | 28 leituras associadas em 14 parâmetros, 8 aprovados e 6 reprovados. Parecer REPROVADO. |
| Dados fictícios com média no limite superior | Parecer APROVADO no executável. |
| Dados fictícios com média acima do limite | Parecer REPROVADO no executável. |
| Repetição da mesma entrada no teste de persistência | Certificado reemitido sem duplicar a medição. |
| Integridade referencial no SQLite | Verificação de chaves estrangeiras sem violações. |

Os quatro certificados no ZIP são resultados emitidos pelo executável. O teste de emissão automatizada aciona o mesmo processamento utilizado pela interface.

## 6. Conclusão

O MVP integra os dois formatos de entrada avaliados, o histórico no SQLite e a emissão do certificado em PDF. Os testes demonstram os dois pareceres e o agrupamento das leituras do MMC. A validação cobre os arquivos do AVA e os cenários fictícios descritos acima.

Repositório do projeto: https://github.com/najuanguth/projeto-aplicado-desafio-2
