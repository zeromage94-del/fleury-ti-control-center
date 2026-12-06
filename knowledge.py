"""Base de conhecimento de suporte (procedimentos passo a passo).

Os artigos iniciais são procedimentos genéricos de suporte Windows escritos para
este projeto. A equipe pode adicionar, editar e favoritar procedimentos; artigos
padrão podem ser favoritados, mas não excluídos.
"""
import json

CATEGORIES = ('Impressoras', 'Zebra', 'PINPAD', 'Rede', 'Windows', 'Disco', 'Instalação', 'Drivers',
              'Serviços', 'Limpeza', 'Problemas frequentes')

SCHEMA = '''CREATE TABLE IF NOT EXISTS kb_articles(
  id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE, category TEXT NOT NULL, title TEXT NOT NULL,
  summary TEXT DEFAULT '', steps TEXT DEFAULT '[]', commands TEXT DEFAULT '[]', warnings TEXT DEFAULT '',
  tags TEXT DEFAULT '', builtin INTEGER DEFAULT 0, favorite INTEGER DEFAULT 0, author TEXT DEFAULT '',
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL)'''

SEED = [
    ('impressora-nao-imprime', 'Impressoras', 'Impressora não imprime / fila parada',
     'Documentos ficam na fila e não saem.',
     ['Selecione o computador-alvo e abra Impressoras → Atualizar lista.',
      'Verifique o status da impressora e se está Offline ou com erro.',
      'Use "Testar conexão" para validar ping e a porta (9100 para IP, 445 para servidor).',
      'Abra "Diagnosticar fila" para ver trabalhos com erro ou antigos.',
      'Se houver trabalhos travados, avise o usuário e use "Limpar fila" (documentos pendentes serão perdidos).',
      'Reinicie o Spooler se a fila não esvaziar.',
      'Envie uma página de teste do Windows para confirmar.'],
     ['Get-Printer | Format-Table Name,PrinterStatus,PortName', 'Restart-Service Spooler'],
     'Limpar a fila descarta documentos pendentes; reiniciar o Spooler interrompe todas as impressoras do computador.', 'spooler fila travada'),
    ('impressora-offline', 'Impressoras', 'Impressora aparece offline',
     'Windows mostra a impressora como offline.',
     ['Confira energia, cabo de rede/USB e o visor da impressora.',
      'Teste a porta a partir do computador-alvo (Impressoras → Testar conexão).',
      'Se o IP mudou, ajuste a porta ou adicione a impressora pelo novo IP (com driver homologado).',
      'Para impressora compartilhada, verifique se o servidor de impressão responde na porta 445.'],
     ['ping <ip-da-impressora>', 'Test-NetConnection <ip> -Port 9100'], '', 'offline ip porta'),
    ('adicionar-impressora-ip', 'Impressoras', 'Adicionar impressora por IP',
     'Instalação de impressora de rede com driver já homologado.',
     ['Confirme com o inventário de impressoras o IP fixo/reserva DHCP.',
      'Verifique se o driver do fabricante já está instalado (Impressoras → Drivers).',
      'Use "Adicionar por IP" informando nome, IP, porta (9100) e driver.',
      'Envie página de teste e defina como padrão na sessão do usuário, se necessário.'],
     ['Add-PrinterPort -Name IP_x.x.x.x -PrinterHostAddress x.x.x.x', 'Add-Printer -Name ... -DriverName ... -PortName ...'],
     'O aplicativo não instala drivers de fontes externas.', 'adicionar ip driver'),
    ('zebra-sem-imprimir', 'Zebra', 'Zebra não imprime etiquetas',
     'Etiquetas não saem ou saem em branco.',
     ['No módulo Zebra, liste as Zebra do computador e confira porta, driver e fila.',
      'Para Zebra em rede, consulte o estado (~HS) após confirmar que o modelo é ZPL.',
      'Verifique sinalizadores: sem mídia, cabeçote aberto, pausada, sem ribbon.',
      'Se pausada, pressione PAUSE no painel; se sem mídia/ribbon, reabasteça e feche o cabeçote.',
      'Etiqueta em branco: conferir modo térmico direto x transferência e o tipo de mídia.',
      'Limpar fila travada pelo módulo Impressoras, se necessário.'],
     ['~HS (estado)', '~HI (identificação)'], 'Não envie comandos de calibração ou reset sem o manual do modelo.', 'zebra zpl etiqueta'),
    ('zebra-desalinhada', 'Zebra', 'Etiqueta Zebra desalinhada / pulando',
     'Impressão fora de posição ou pulando etiquetas.',
     ['Confirme o tipo de mídia (gap, marca preta, contínua) e o tamanho no driver ZDesigner.',
      'Verifique o DPI do modelo (~HI) e o modelo de etiqueta usado pelo sistema.',
      'Calibre pelo painel conforme o manual do modelo (ZD/ZT/GK).',
      'Teste com etiqueta de homologação e dados fictícios.'],
     [], 'Não utilizar dados reais de pacientes em testes.', 'calibração mídia'),
    ('pinpad-nao-comunica', 'PINPAD', 'PINPAD não comunica',
     'Aplicativo de pagamento não encontra o PINPAD.',
     ['Confirme que não há transação em andamento.',
      'No módulo PINPAD, execute o diagnóstico: dispositivo, porta COM, driver e serviços TEF.',
      'Se o dispositivo estiver com erro de driver, reinstale o driver homologado do fabricante.',
      'Confira se a porta COM configurada no TEF corresponde à detectada.',
      'Reinicie o serviço TEF apenas após confirmar que não há pagamento em curso.',
      'Erros de credenciadora/criptografia: acionar o fornecedor do TEF.'],
     [], 'Nunca executar transações de teste fora do ambiente de homologação. Não registrar dados de cartão.', 'tef com usb'),
    ('sem-internet', 'Rede', 'Usuário sem rede / sem internet',
     'Sem acesso a sistemas ou internet.',
     ['Rede → Configuração local do computador-alvo: verifique IP, gateway e DNS.',
      'IP 169.254.x.x indica falha de DHCP: verificar cabo/porta e renovar IP (com confirmação).',
      'Ping no gateway e em um host corporativo; depois teste DNS (nslookup).',
      'Se o nome não resolve mas o IP responde, limpe o cache DNS.',
      'Verifique proxy (netsh winhttp show proxy) e VPN.'],
     ['ipconfig /all', 'ping <gateway>', 'nslookup <host>', 'ipconfig /flushdns'],
     'ipconfig /release em sessão remota derruba a conexão: o aplicativo só permite release localmente.', 'dhcp dns gateway'),
    ('dns-nao-resolve', 'Rede', 'Nome não resolve (DNS)', 'Sites/sistemas por nome não abrem.',
     ['Consulte DNS a partir do computador-alvo com servidor padrão e com o servidor corporativo.',
      'Compare com a consulta feita da estação do técnico.',
      'Limpe o cache DNS do alvo e repita.', 'Persistindo, encaminhe à equipe de infraestrutura com o resultado.'],
     ['Resolve-DnsName <nome>', 'ipconfig /flushdns'], '', 'dns nslookup'),
    ('pc-lento', 'Problemas frequentes', 'Computador lento', 'Lentidão geral relatada pelo usuário.',
     ['Execute o Diagnóstico completo e verifique CPU, RAM, disco e eventos.',
      'Consulte processos com maior consumo (Terminal → tasklist ou Console de diagnóstico).',
      'Verifique espaço livre e execute Limpeza → Analisar.',
      'Verifique reinicialização pendente e tempo ligado; agende reinício com o usuário.',
      'Use o diagnóstico de disco em 100% se o disco estiver saturado.'],
     [], 'Não desativar antivírus/EDR nem serviços de segurança para "ganhar desempenho".', 'lentidão desempenho'),
    ('disco-100', 'Disco', 'Disco em 100%', 'Uso de disco constantemente em 100%.',
     ['Execute o diagnóstico de HD 100% (processos com I/O, fila, latência e eventos).',
      'Eventos 7/51/55/129/153/157 indicam problema físico: priorizar backup e chamado de hardware.',
      'Identifique o processo causador antes de reiniciar SysMain/WSearch (teste pontual).',
      'HDD mecânico saturado com frequência: avaliar troca por SSD.'],
     ['chkdsk C: /scan'], 'SFC/DISM não corrigem defeito físico.', 'io hd ssd'),
    ('pouco-espaco', 'Limpeza', 'Pouco espaço em disco', 'Unidade C: quase cheia.',
     ['Limpeza → Analisar para estimar o espaço recuperável e ver pastas grandes.',
      'Execute limpeza personalizada das categorias seguras (temporários, miniaturas, WER).',
      'Downloads/Área de Trabalho do usuário: orientar o usuário; o aplicativo não apaga arquivos pessoais.',
      'Cache do Windows Update: usar a Limpeza de Disco do Windows se necessário.'],
     [], 'Nunca apagar documentos, perfis ou dados de aplicativos.', 'espaço temp'),
    ('sfc-dism', 'Windows', 'Reparar arquivos do Windows (SFC e DISM)', 'Erros de sistema, telas e componentes corrompidos.',
     ['Crie um ponto de restauração.', 'Execute DISM CheckHealth e, se necessário, ScanHealth.',
      'Se houver corrupção, execute DISM RestoreHealth (pode exigir acesso ao Windows Update/WSUS).',
      'Em seguida execute SFC /scannow.', 'Reinicie no horário combinado com o usuário.'],
     ['DISM /Online /Cleanup-Image /RestoreHealth', 'sfc /scannow'], 'Executar fora do horário de atendimento crítico.', 'sfc dism reparo'),
    ('windows-update', 'Windows', 'Windows Update com falha / pendente', 'Atualizações não instalam ou reinício pendente.',
     ['Consulte o status de atualizações e reinício pendente.',
      'Verifique os serviços wuauserv e BITS.', 'Consulte eventos de Setup/System.',
      'Siga a política de WSUS/Intune da empresa; não forçar atualizações fora da janela.'],
     [], '', 'update wsus'),
    ('restauracao', 'Windows', 'Pontos de restauração', 'Criar e usar pontos de restauração com segurança.',
     ['Verifique se a Proteção do Sistema está ativada.', 'Crie um ponto antes de alterações em drivers/software.',
      'A restauração em si é feita com rstrui.exe na máquina, com o usuário ciente; nunca automática.'],
     ['rstrui.exe'], 'Restaurar desfaz instalações de programas e drivers após o ponto.', 'restore'),
    ('driver-problema', 'Drivers', 'Dispositivo com erro no Gerenciador de Dispositivos', 'Dispositivo com ponto de exclamação.',
     ['Windows → Dispositivos e drivers: veja o código de erro e o significado.',
      'Códigos 28/24: driver ausente — instalar pacote homologado do fabricante.',
      'Código 22: desabilitado — confirme se não foi desabilitado por política.',
      'Código 43: dispositivo relatou falha — testar outra porta/cabo.'],
     ['devmgmt.msc'], 'Não instalar drivers de sites de terceiros.', 'driver pnp'),
    ('servico-parado', 'Serviços', 'Serviço automático parado', 'Serviço necessário não está em execução.',
     ['Serviços → pesquise o serviço e confira estado e inicialização.',
      'Consulte eventos do Service Control Manager.', 'Inicie o serviço; se parar novamente, verifique dependências e logs.'],
     ['sc qc <serviço>', 'Get-WinEvent -LogName System'], 'Serviços de segurança e infraestrutura são protegidos pelo aplicativo.', 'service'),
    ('instalar-software', 'Instalação', 'Instalar software aprovado', 'Instalação padronizada pelo catálogo.',
     ['Selecione o computador-alvo classificado como computador.',
      'Software Center → selecione aplicativos do catálogo aprovado → Instalar.',
      'Acompanhe a fila; códigos 0 e 3010 indicam sucesso (3010 = reinício necessário).',
      'Pacotes internos (MSI/EXE) só são executados com SHA256 conferido.'],
     [], 'Não executar instaladores desconhecidos.', 'winget msi'),
    ('impressao-lenta', 'Impressoras', 'Impressão lenta ou com atraso', 'Trabalhos demoram para sair.',
     ['Verifique latência com ping para a impressora.', 'Consulte o tamanho e a quantidade de trabalhos na fila.',
      'Confira se o driver é o recomendado e a versão.', 'Avalie se a impressão passa por servidor sobrecarregado.'],
     [], '', 'lenta'),
    ('rede-wifi', 'Rede', 'Wi-Fi instável', 'Quedas ou sinal fraco.',
     ['Rede → Configuração local: verifique o sinal e o canal (netsh wlan show interfaces).',
      'Compare com conexão cabeada quando possível.', 'Atualize o driver do adaptador com pacote homologado.'],
     ['netsh wlan show interfaces'], '', 'wifi sinal'),
    ('usuario-sem-perfil', 'Problemas frequentes', 'Usuário com perfil temporário', 'Windows informa que entrou com perfil temporário.',
     ['Não apague perfis pelo aplicativo.', 'Verifique eventos de User Profile Service.',
      'Encaminhe ao procedimento corporativo de correção de perfil, com backup prévio.'],
     [], 'Perfis contêm dados do usuário; qualquer correção exige backup.', 'perfil'),
]


def initialize(connection, now):
    connection.execute(SCHEMA)
    for slug, cat, title, summary, steps, commands, warnings, tags in SEED:
        connection.execute('INSERT OR IGNORE INTO kb_articles(slug,category,title,summary,steps,commands,warnings,tags,builtin,'
                           'author,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,1,?,?,?)',
                           (slug, cat, title, summary, json.dumps(steps, ensure_ascii=False),
                            json.dumps(commands, ensure_ascii=False), warnings, tags, 'Fleury TI Control Center', now, now))


def decode(row):
    item = dict(row)
    for key in ('steps', 'commands'):
        try:
            item[key] = json.loads(item.get(key) or '[]')
        except ValueError:
            item[key] = []
    item['builtin'] = bool(item['builtin'])
    item['favorite'] = bool(item['favorite'])
    return item


def _text(value, limit, required=False, label='Campo'):
    value = value if isinstance(value, str) else ''
    value = value.strip()
    if any(ord(ch) < 32 and ch not in '\n\t' for ch in value):
        raise ValueError(label + ' contém caracteres inválidos.')
    if required and len(value) < 3:
        raise ValueError(label + ' obrigatório.')
    return value[:limit]


def _lines(value, max_items=40, limit=400):
    if isinstance(value, str):
        value = value.splitlines()
    if not isinstance(value, list):
        return []
    return [_text(x, limit) for x in value if isinstance(x, str) and x.strip()][:max_items]


def validate(body):
    category = body.get('category')
    if category not in CATEGORIES:
        raise ValueError('Categoria inválida.')
    return {'category': category, 'title': _text(body.get('title'), 160, True, 'Título'),
            'summary': _text(body.get('summary'), 600), 'steps': _lines(body.get('steps')),
            'commands': _lines(body.get('commands'), 20, 300), 'warnings': _text(body.get('warnings'), 800),
            'tags': _text(body.get('tags'), 200)}
