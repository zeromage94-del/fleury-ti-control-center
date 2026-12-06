'use strict';
MENUS.push(['integrations','link','Integrações e Zebra']);
S.integrationCatalog=null;
S.integrationStatus=null;
S.adminScripts=[];
S.zebraLive=null;
S.zebraLiveIp='';
S.zebraLivePort=9100;
function zebraLiveView(state){
 if(!state)return '';
 if(state.error)return `<div class="note red"><strong>Sem comunicação:</strong> ${esc(state.error)}</div>`;
 const d=state.result||{};
 const id=d.Identificacao||{};
 const probs=d.Problemas||[];
 const head=probs.length
  ?`<div class="note red"><strong>Impressora com problema:</strong> ${probs.map(esc).join(' · ')}</div>`
  :`<div class="note green">Impressora pronta: sem problemas reportados pela Zebra.</div>`;
 const ident=[['Modelo',id.Modelo],['Firmware',id.Firmware],['Resolução',id.DotsPorMm?id.DotsPorMm+' dots/mm':''],['Endereço',d.Impressora+':'+d.Porta]]
  .filter(([,v])=>v).map(([k,v])=>`<div class="kv-row"><span class="kv-label">${k}</span><span class="kv-value">${esc(v)}</span></div>`).join('');
 return `${head}${ident}<details class="section-gap"><summary>Estado detalhado</summary>${prettyData(d.Estado)}</details><p class="hint">${esc(d.Nota||'')}</p>`;
}
const previousIntegrationRender=render;
function integrationsPage(){
 const c=S.integrationCatalog;
 const m=selected();
 const st=S.integrationStatus||{};
 const zplOn=st.zpl??S.stats.zpl_rest_configured;
 const zamOn=st.zammad??S.stats.zammad_configured;
 const winutilOn=st.winutil;
 const badge=(on,label)=>on===undefined?'':`<span class="chip ${on?'green':'yellow'}">${esc(label)}: ${on?'Configurado':'Pendente'}</span>`;
 const opts=items=>items.map(x=>`<option value="${esc(x.id)}">${esc(x.name)} · ${esc(x.address||x.id)}</option>`).join('');
 const scriptOut=S.adminScriptResult&&S.adminScriptResult.Maquina===m?.target?prettyData(S.adminScriptResult):'';
 return pageHead('Integrações e Zebra','Diagnóstico ao vivo das Zebra de rede e conectores configurados pela equipe de TI.')+
 panel('Zebra • diagnóstico ao vivo (somente leitura)','printer',`<div class="panel-body">
 <p class="hint">Pergunta o estado real à impressora Zebra de rede (comandos ~HS/~HI). <strong>Não imprime, não calibra e não envia dados de etiqueta.</strong> Mostra se está sem mídia, com cabeçote aberto, pausada, sem ribbon, com buffer cheio ou temperatura fora do limite — as causas mais comuns de etiqueta que não sai.</p>
 <div class="toolbar-group">
 <input class="field compact-field" id="zebra-live-ip" placeholder="IP interno da Zebra (ex.: 10.0.0.50)" value="${esc(S.zebraLiveIp||'')}">
 <select class="select" id="zebra-live-port"><option value="9100" ${Number(S.zebraLivePort)===6101?'':'selected'}>Porta 9100 (RAW)</option><option value="6101" ${Number(S.zebraLivePort)===6101?'selected':''}>Porta 6101</option></select>
 <button class="btn primary" data-act="zebra-live">${ico('wifi')} Consultar estado</button></div>
 ${zebraLiveView(S.zebraLive)}
 <p class="hint">Para Zebra ligada por USB/serial, use o diagnóstico pelo computador no módulo Manutenção (driver, porta e fila).</p></div>`)+
 `<div class="section-gap">${panel('Zebra • zpl-rest','printer',`<div class="panel-body"><button class="btn" data-act="zebra-load">Carregar impressoras e modelos</button>
 ${c?`<p><label>Impressora <select class="select" id="zebra-printer">${opts(c.printers)}</select></label></p><p><label>Modelo <select class="select" id="zebra-label">${opts(c.labels)}</select></label></p>
 <p><label>Variáveis do modelo (JSON; use dados fictícios no teste)<textarea class="field" id="zebra-data" rows="4">{}</textarea></label></p>
 <button class="btn primary" data-act="zebra-print" ${!c.printers.length||!c.labels.length?'disabled':''}>Imprimir etiqueta</button>`:'<p>Configure FLEURY_ZPL_REST_URL no ambiente da estação (ou no arquivo .env) e carregue o catálogo.</p>'}
 <p class="hint">Sem preview externo. O pedido vai ao servidor configurado e consome uma etiqueta física. Confira a fila antes de repetir após erro ou timeout.</p></div>`,badge(zplOn,'zpl-rest'))}</div>`+
 `<div class="section-gap">${panel('WinUtil oficial • estação do técnico','download',`<div class="panel-body"><p>Abra a cópia local revisada do WinUtil em janela própria. Requer sessão administrativa autorizada. A seleção global de máquina não se aplica ao WinUtil original.</p><button class="btn primary" data-act="winutil-launch">Abrir WinUtil local</button> <button class="btn" data-act="winutil-repo">Repositório oficial</button><p class="hint">Configure FLEURY_WINUTIL_PATH e FLEURY_WINUTIL_SHA256. As operações internas do WinUtil têm registro próprio; o Fleury audita sua abertura.</p></div>`,badge(winutilOn,'WinUtil'))}</div>`+
 `<div class="section-gap">${panel('Zammad','ticket',`<div class="panel-body"><p>Importa até 300 chamados por sincronização, usando as permissões do token. Alterações da fila local não são enviadas ao Zammad.</p><button class="btn" data-act="zammad-sync">Sincronizar Zammad</button></div>`,badge(zamOn,'Zammad'))}</div>`+
 `<div class="section-gap">${panel('Scripts administrativos • consultas','code',`<div class="panel-body"><div class="toolbar-group">${machinePicker('integrations-machine-picker')}<button class="btn" data-act="scripts-load">Carregar biblioteca</button></div><p class="hint">Usam o computador selecionado (${m?esc(m.name+' · '+m.target):'nenhum'}) e as permissões WinRM existentes.</p><div class="action-grid">${S.adminScripts.map(x=>`<button class="btn" data-act="admin-script" data-key="${esc(x.key)}">${esc(x.name)}</button>`).join('')}</div>${scriptOut}</div>`)}</div>`;
}
render=function(){
 if(S.page!=='integrations')return previousIntegrationRender();
 sidebar();
 main.innerHTML=integrationsPage()+`<footer class="page-credit">Criado por Ana Tazinaffo</footer>`;
 document.querySelector('#user-name').textContent=S.stats.username||'Técnico de TI';
 document.querySelector('#avatar').textContent=(S.stats.username||'T').trim().slice(0,1).toUpperCase();
 document.querySelector('#search-icon').innerHTML=ico('search');
 syncGlobalTarget();
};
const previousIntegrationSwitch=switchPage;
switchPage=function(page){
 previousIntegrationSwitch(page);
 if(page==='integrations'&&!S.integrationStatus){
  request('integrations/status').then(d=>{S.integrationStatus=d;if(S.page==='integrations')render();}).catch(()=>{});
 }
};
main.addEventListener('change',e=>{
 if(e.target.id==='integrations-machine-picker')setActiveTarget(e.target.value);
 if(e.target.id==='zebra-live-port')S.zebraLivePort=Number(e.target.value)||9100;
});
main.addEventListener('input',e=>{if(e.target.id==='zebra-live-ip')S.zebraLiveIp=e.target.value;});
const previousIntegrationAct=act;
act=async function(action,data={}){
 if(action==='zebra-live'){
  const ip=(document.querySelector('#zebra-live-ip')?.value||S.zebraLiveIp||'').trim();
  const port=Number(document.querySelector('#zebra-live-port')?.value||S.zebraLivePort||9100);
  if(!ip)return toast('Informe o IP da impressora Zebra.',true);
  S.zebraLiveIp=ip;S.zebraLivePort=port;
  return busyCall(async()=>{
   try{const d=await request('zebra/live-status',{ip,port});S.zebraLive={result:d.result};}
   catch(e){S.zebraLive={error:e.message};}
   render();
  },'');
 }
 if(action==='zebra-load')return busyCall(async()=>{const d=await request('zebra/catalog');S.integrationCatalog=d.result;render();},'Catálogo Zebra carregado.');
 if(action==='scripts-load')return busyCall(async()=>{S.adminScripts=await request('scripts/catalog');render();},'');
 if(action==='admin-script'){
  const m=currentMachine();if(!m)return;
  return busyCall(async()=>{const d=await request(`scripts/run?target=${encodeURIComponent(m.target)}&key=${encodeURIComponent(data.key)}`);S.adminScriptResult={Maquina:m.target,Consulta:data.key,Resultado:d.result};render();},'Consulta concluída.');
 }
 if(action==='zebra-print'){
  const printer=document.querySelector('#zebra-printer').value,label=document.querySelector('#zebra-label').value;
  let variables;try{variables=JSON.parse(document.querySelector('#zebra-data').value);}catch{toast('Informe JSON válido.',true);return;}
  const p=S.integrationCatalog.printers.find(x=>x.id===printer),l=S.integrationCatalog.labels.find(x=>x.id===label);
  if(!p||!l)return toast('Selecione impressora e modelo.',true);
  return showModal({title:'Imprimir etiqueta Zebra?',desc:`Destino: ${p.name} (${p.address}). Modelo: ${l.name}. Será enviado ao servidor ZPL configurado. Confira as variáveis e a impressora antes de confirmar.`,actionText:'Confirmar impressão',onConfirm:async()=>{const d=await request('zebra/print',{printer,label,data:variables,confirm:true});toast(d.result.message);}});
 }
 if(action==='winutil-launch')return showModal({title:'Abrir WinUtil na estação local?',desc:'Abre a cópia revisada na estação deste técnico, em uma janela separada. As operações dentro do WinUtil não são registradas pelo Fleury. Não executa na máquina selecionada no topo.',actionText:'Abrir cópia revisada',onConfirm:async()=>{const d=await request('winutil/launch',{confirm:true});toast(d.result.message);}});
 return previousIntegrationAct(action,data);
};
const previousIntegrationWinutil=winutil;
winutil=function(){return previousIntegrationWinutil()+`<div class="section-gap"><button class="btn primary" data-act="winutil-launch">Abrir WinUtil local revisado</button></div>`;};
