# Estado atual: v1.3.2 (revisão corporativa)

28/11/2026: **Correções de compatibilidade corporativa Windows/Active Directory e interface web**, preservando todas as travas de segurança existentes (identidade Windows do técnico, sem habilitar WinRM/TrustedHosts/GPO/firewall/ExecutionPolicy automaticamente, sem segredos em logs ou navegador).

- **Backend / PowerShell 5.1 / WinRM corporativo**:
  - `app.py`: execução direta em sessão local quando o alvo é o próprio computador (`localhost`, `127.0.0.1`, `$env:COMPUTERNAME` ou IP local); resolução de IPv4 para hostname/FQDN DNS (e nome cadastrado válido) antes de `Invoke-Command` e `Enter-PSSession` para compatibilidade com Kerberos em domínio AD sem usar `TrustedHosts`; fallback automático para `Invoke-Command -UseSSL` (porta 5986, mantendo validação de CA) quando HTTP/5985 é recusado; fallback de `Restart-Computer` via WinRM quando DCOM/WMI estiver bloqueado por firewall.
  - `app.py`: forçada codificação UTF-8 no console PowerShell (`[Console]::OutputEncoding`, `$OutputEncoding` e `$ProgressPreference='SilentlyContinue'`), limpeza de blobs `#< CLIXML` e mensagens orientadas em português para erros de Kerberos/acesso negado/WinRM; remoção de metadados internos WinRM (`PSComputerName`, `RunspaceId`, `PSShowComputerName`).
  - `software_catalog.py` e `maintenance.py`: corrigida falha do PowerShell 5.1 em comandos nativos (`winget.exe`, `dism.exe`, `chkdsk.exe`, `sfc.exe`) onde `$ErrorActionPreference='Stop'` + `2>&1` causava exceção `NativeCommandError` antes da leitura de `$LASTEXITCODE`; preferência pelo binário real `ProgramFiles\WindowsApps\Microsoft.DesktopAppInstaller_*` em vez do alias de execução de 0 bytes; conversão explícita de enums e datas (`[string]`, `yyyy-MM-dd HH:mm:ss`) e remoção de NUL bytes do `sfc.exe`.
  - `admin_scripts.py`: `Get-WinEvent` usa `-ErrorAction SilentlyContinue` (evita erro quando não há falhas recentes/eventos de backup), fallback somente leitura em `root\SecurityCenter2` quando antivírus/EDR corporativo substitui o Defender, e formatação legível de enums/datas.
  - `app.py` e `device_discovery.py`: sondagem TCP concorrente em `probe()`, filtragem de estados inteiros (`0`/`1`) e MACs de broadcast/zerados em `Get-NetNeighbor`, exclusão de adaptadores virtuais (`vEthernet|WSL|Docker|VMware|VirtualBox`) em `local_segments()`, resolução reversa de hostname na descoberta preservando nomes manuais, e fallback TCP em `/api/machines/verify` quando ICMP estiver bloqueado por firewall.
  - `app.py` e `launcher.py`: suporte opcional a `.env` local em `data/.env` apenas para chaves `FLEURY_*` não definidas no ambiente; WAL configurado na inicialização do SQLite com `busy_timeout`; suporte a portas já em execução abrindo o navegador na instância ativa; proteção contra fórmula CSV na exportação e normalização de prioridades/status PT/EN na importação; rotação de `runtime.log` acima de 5 MB.
  - `build_windows.py`: adicionada opção `--source-only` para gerar pasta e ZIP enxutos apenas com código-fonte legível (`Fleury_TI_Fonte_Portatil_v1.3.2`) em `entrega_windows/`, sem executáveis não assinados nem dados locais.
- **Interface web (`static/`)**:
  - `fleet.js` e `selection.js`: restaurados busca (`#table-search`), menu de contexto de linha (`data-machine-row` sem interferir no `<select>` de classificação), coluna MAC/última resposta, barra de alvo selecionado e painéis laterais `Acesso rápido` e `Detalhes da máquina` na aba `Máquinas da Rede`; escopo por máquina em `S.softwareResult`, preservação de `<details>` abertos na atualização da fila e polling silencioso em segundo plano.
  - `app.js`, `extra.js`, `workstation.js`, `upgrade.js`, `integrations.js`: indicador visual de operação em andamento no topo, operações locais (`tickets`, `add-machine`, patrimônio/fotos, classificação) desacopladas de bloqueio remoto, decodificação UTF-8 com fallback Windows-1252 na importação CSV, unificação de `setActiveTarget`, correção de rodapé/cabeçalho/badges e seletor de máquina em `Integrações e Zebra`, e atualização das informações reais em `Configurações`.
- **Verificação local executada em 28/11/2026**:
  - `python -m unittest discover -s tests -v`: **76 testes Python aprovados** (incluindo parser sintático real do PowerShell para todos os scripts predefinidos + `remote_script` + `restart_machine`, testes reais locais de UTF-8 e captura de stderr no PowerShell 5.1, geração `--source-only` limpa, e testes simulados/mockados de rede, WinRM, Zebra, Zammad, fila de software, CSV e SQLite).
  - `python build_windows.py --source-only`: gerados pasta e ZIP `Fleury_TI_Fonte_Portatil_v1.3.2` com checksum `SHA256_FONTE.txt` em `entrega_windows/`.
  - Verificação em navegador real **Microsoft Edge Headless**: carregamento completo dos 8 scripts em ordem, renderização das 14 abas sem erros JavaScript ou rejeições assíncronas, filtro da tabela de máquinas, redirecionamento `winutil -> software`, indicador de status ocupado e envio de modal local.
  - `node tests/ui_smoke.cjs` não executado localmente porque o Node.js não está instalado neste ambiente (cobertura equivalente validada pelo teste Python `test_frontend_actions_and_script_order` e pelo Microsoft Edge Headless).
  - **Limites**: não foram executados testes contra máquinas remotas Windows/WinRM de produção, impressora física Zebra ou servidor Zammad corporativo real neste ambiente.

---

25/10/2026: **v1.3.2 compilada e testada no Windows**, incluindo a correção da descoberta de vizinhos por IPv4 (PR #4, commit `c7b434911f598f54cc192509e2cddacaaae57328`). O [workflow Windows aprovado](https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/40189673998) executou **62 testes Python**, regressões JavaScript, build portátil/instalador, inicialização/reinicialização do portátil, abertura do instalado, API loopback e preservação do SQLite na desinstalação. [Artefatos compilados](https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/40189673998/artifacts/12596464419), expiração **08/11/2026 11:38:59 UTC**.

- `Fleury_TI_Portatil_v1.3.2_Windows_x64.zip`: SHA256 `439e84dbff90b0e70185c1847eaa8a4d8e27e4661039456510541acb7fd7f511`.
- `Fleury_TI_Instalador_v1.3.2_Windows_x64.exe`: SHA256 `37969a86f3edfd179d0633fc9d9e1f6804fd2e60c91a360915f69ade83d95977`.

[Relatório de simulação](VALIDACAO_1.3.2.md) e [roteiro de homologação P0](HOMOLOGACAO_P0.md). **Nenhuma validação em impressora física, WinRM/RDP corporativo, restauração real ou manutenção em produção foi realizada**. Issue P0 #1 permanece aberta. O histórico abaixo refere-se às versões anteriores.

# Validação da migração

Data: 20/10/2026. Base: ZIP v1.2 do usuário.

## Build Windows confirmado

Execução aprovada: https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/39470794430

Commit compilado: `78ccf95b4db5ef068a9413655ab0e5ed46ba36f9`. Os 32 testes Python e o teste JavaScript passaram no runner Windows. PyInstaller e Inno Setup geraram os dois formatos e SHA256; o artefato foi enviado e confirmado na API do GitHub.

- Portátil: `Fleury_TI_Portatil_v1.2.1_Windows_x64.zip`, SHA256 `bc8b93c5c9db8ebce8064f0f0ff71d92d66a70a06c9b6bf13f3d248a368b7a80`.
- Instalador: `Fleury_TI_Instalador_v1.2.1_Windows_x64.exe`, SHA256 `c60e9cc80b7850bdcce56ea5633151b1eae20af2740e7834b328419fade0a83f`.
- Download: https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/39470794430/artifacts/12286767549 (retenção de 14 dias).

A alteração subsequente do workflow apenas evita rebuild por documentação; não altera código do aplicativo. Instalação e execução dos binários em VM limpa ainda precisam de homologação, conforme issue #3.

## Verificado localmente

- Sintaxe Python dos módulos alterados.
- Dez testes com mocks: fechamento SQLite, URL/TLS, IDs Zebra, confirmação, variáveis sem comandos ZPL, redirecionamento, sigilo de tokens, hash WinUtil e auditoria.
- Oito testes existentes: catálogo, limpeza e proteção de pontos de restauração.
- Sete scripts JavaScript carregados juntos em ordem; todas as páginas renderizadas num DOM de teste; 48 referências de ações verificadas. Não equivale a teste visual em navegador.

## Validação pendente no ambiente real

- Testes HTTP existentes: sandbox local bloqueou sockets (WinError 10013). Foram executados com sucesso no runner Windows, após correção do fechamento SQLite.
- WinRM, RDP, Zebra, Zammad e WinUtil não executados em produção. Exigem configuração e homologação.
- Notas de vídeos herdadas do ZIP não comprovam reanálise nesta migração.

## Mudanças

- zpl-rest aceita HTTPS sem porta explícita, preserva IDs e inclui modelos/impressão confirmada.
- WinUtil por hash de cópia local, sem alterar ExecutionPolicy.
- Consultas administrativas fixas e auditadas.
- Resultado DISM/SFC/CHKDSK respeita código de saída.
- Atualização periódica preserva campos enquanto estão em edição.
- Corrigido vazamento de conexões SQLite: transação com commit/rollback e fechamento obrigatório, inclusive em exceções. O primeiro workflow revelou bloqueio do banco no encerramento dos testes Windows.
- README, AGENTS, workflow Windows, exclusões de dados locais e backlog.

## v1.3 com build aprovado

Implementados catálogo visual WinUtil remoto, fila assíncrona persistente, escopo machine obrigatório, classificação de dispositivos, seletores por grupo e descoberta ICMP/TCP multissegmento.

Verificação local: 41 testes Python aprovados; oito scripts JavaScript carregados e todas as telas renderizadas no teste de interface. No navegador, com base fictícia e execução remota substituída por simulação: clique em instalar enviou tarefa sem modal; impressora selecionada bloqueou instalação; fila mostrou conclusão. Nenhum aplicativo foi instalado em equipamento real durante esses testes.

Build v1.3 aprovado no commit `fdc2c11df3261aed5fa420f6a138e7cc8203c531`: https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/39476581622

O runner Windows aprovou 41 testes Python, oito scripts JavaScript e renderização de todas as páginas, além de gerar e enviar os binários.

Download v1.3: https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/39476581622/artifacts/12289103674

- `Fleury_TI_Portatil_v1.3_Windows_x64.zip`: SHA256 `3d7fbb4510d31ee30d7812fcc32147157bf5740ad3cbe9dc2308588bbe0912a7`.
- `Fleury_TI_Instalador_v1.3_Windows_x64.exe`: SHA256 `812a26fd73f0aaff2a3758e9508a15bb934e64c3729547727ee9a7c29850bff2`.

Artefatos com retenção de 14 dias. A execução em máquinas reais e a disponibilidade de WinGet/escopo machine no ambiente corporativo ainda precisam de homologação. Não foram realizados testes administrativos reais na rede do usuário.


## v1.3.1 — regressão simulada em 25/10/2026

Base revisada: 9b4f675137e7846211c546b8ac7a16540bef18ad.

- Reproduzidos e corrigidos: limpeza parcial registrada como sucesso; RDP/terminal/reinício sem exigência de computador identificado; detalhes de transporte Zammad expostos na auditoria.
- A limpeza agora devolve ok=false e partial=true quando há falhas ou limite de inspeção; a interface mostra alerta preservando os contadores.
- 56 testes Python descobertos: 55 aprovados localmente e um reservado ao parser PowerShell nativo do runner Windows. Cenários parametrizados cobrem consultas administrativas, scripts fixos, console, manutenção, RDP/terminal/reinício, seleção, descoberta simulada, fila de instalação/desinstalação, Zebra, Zammad paginado, CSV, chamados, patrimônio/imagens, indicadores e auditoria.
- Oito scripts JavaScript carregados, todas as páginas renderizadas e 56 referências de ações verificadas. Esse teste estrutural não comprova todos os cliques num navegador real.
- Testes novos bloqueiam processos e conectividade externa não simulados; usam SQLite e arquivos temporários reais, sem equipamentos corporativos.
- Workflow ampliado: parser PowerShell sem execução administrativa; abertura do portátil duas vezes, instalação silenciosa, abertura do EXE instalado, API loopback com registro fictício, imagem empacotada e preservação do banco após desinstalação. Resultado do novo build deve ser consultado no Actions; não pressupor aprovação antes da execução.

Limite: simulação não executa comandos administrativos contra Windows remoto, nem comprova impressão física, limpeza real, recuperação do Windows, WinGet corporativo ou políticas do domínio. P0 #1 continua pendente de homologação autorizada. Os binários ficam nos artefatos do workflow, não nos arquivos-fonte do Git.

### Build e execução dos pacotes v1.3.1 confirmados

- Commit testado/compilado: `b91a366813cd88e6ecec8ba1a1d3e52ffb2e616c`.
- Workflow concluído com sucesso: https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/40159259493
- Windows Server 2022 / Python 3.12: 56 testes aprovados, incluindo parser PowerShell nativo; oito scripts JS, renderização das páginas e 56 referências de ações verificadas.
- Smoke real dos executáveis no runner descartável aprovado: portátil iniciado e reiniciado, instalador silencioso executado, aplicativo instalado iniciado, API loopback com cadastro fictício, PNG empacotado e desinstalação preservando o banco. Nenhuma operação administrativa remota foi executada.
- Pacote com os dois formatos e SHA256.txt: https://github.com/zeromage94-del/fleury-ti-control-center/actions/runs/40159259493/artifacts/12584998943
- Portátil: `Fleury_TI_Portatil_v1.3.1_Windows_x64.zip`; SHA256 `2073a98ce42fe421f3d65941f62a3a697ecf334f6f52d105e57c1b663803976d`.
- Instalador: `Fleury_TI_Instalador_v1.3.1_Windows_x64.exe`; SHA256 `979ae34eba3e5a066724e112fca1d01e540f2222eda677792d042df7064d2ba9`.
- Expiração informada pela API: 08/11/2026 03:44:30 UTC (retenção de 14 dias).
- A validação no runner não substitui homologação Windows 10/11 corporativo, Zebra física, WinRM/RDP, WinGet e restauração em ambiente autorizado. A P0 permanece aberta.
