# Roteiro do pitch e ficha de entrega AV05

**Solução:** Schulz Calibração - automação da emissão de certificados de calibração.
**Unidade curricular:** Projeto Aplicado I - SENAI.
**Grupo:** 27.
**Integrantes:** Élcio Hemckmeier e Najuan Loss Guth.

## Links

**Vídeo no YouTube:** https://youtu.be/wqC3PNDS_b0
**Visibilidade prevista:** Não listado.
**Repositório:** https://github.com/najuanguth/projeto-aplicado-desafio-2

## Divisão de papéis prevista no roteiro

Najuan Loss Guth: abertura, problema, proposta de valor, ganhos estimados e encerramento.
Élcio Hemckmeier: estrutura do repositório, arquitetura, regras, execução do aplicativo, consulta ao SQLite e certificados.

## Roteiro resumido

0:00 a 2:00 - Slides 1 a 5. Equipe, processo atual, riscos, fluxo da solução e valor para Engenharia, Qualidade e TI.
2:00 a 3:10 - Slides 6 e 7. Estrutura do projeto no GitHub, classes, modelo relacional e regra de aprovação.
3:10 a 4:30 - Slide 8 e aplicativo. Mostrar a planilha com espaços extras e vírgulas, emitir o certificado aprovado e abrir o PDF.
4:30 a 6:30 - Slide 9 e SQLite. Consultar o banco, emitir o cenário reprovado e reemitir o aprovado sem duplicar.
6:30 a 7:00 - Slide 10. Comparar os dois certificados.
7:00 a 8:30 - Slides 11 e 12. Antes e depois, ganho estimado e próximos passos.

## Cenários demonstrados

Dados fictícios em mm. Nominal 10,00 e tolerâncias de -0,10 e +0,10 nos dois exemplos.
APROVADO: leituras 10,10 e 10,10, média 10,10, dentro do limite inclusivo.
REPROVADO: leituras 10,20 e 10,20, média 10,20, acima do limite superior 10,10.
O saneamento remove espaços excedentes e interpreta vírgula decimal. A consulta com JOIN relaciona técnico, equipamento e medição.

## Limites e estimativas

A incerteza não integra o cálculo do parecer. A aplicação não aplica assinatura digital. Integrações ERP/MES e dashboard são evoluções propostas.
O slide de ganhos usa o volume de 600 a 700 calibrações por mês informado pela empresa (AV01) e os tempos hipotéticos de 10 minutos no processo atual e 2 minutos com o aplicativo. Isso corresponde a 80 a 93 horas por mês e redução hipotética de 80%, se todas passassem pelo aplicativo. Não são ganhos medidos na Schulz. O ROI financeiro depende dos custos de implantação, manutenção e hora de trabalho.
