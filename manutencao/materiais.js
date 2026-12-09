
const matLevels=['familia','grupo',...Array.from({length:7},(_,i)=>'subgrupo'+(i+1))];
let matCompanies=[],matCompanySeq=0,matPaths=[],matOs=null,matProduct=null,matOffset=0,matSearchSeq=0,matFilterLoaded=false,matTimer=null,matReturn=null;
const matQty=x=>Number(x||0).toLocaleString('pt-BR',{maximumFractionDigits:6});
const matStates={PENDENTE:'Aguardando aprovação',REJEITADA:'Rejeitada',AGUARDANDO_ALMOXARIFADO:'Aguardando almoxarifado',APROVADA_PENDENTE_CPS:'Aprovada · integração CPS pendente',ENVIADA_CPS:'Solicitação CPS gerada',CANCELADA:'Cancelada'};
function matMessage(t,bad=false){$('matMsg').textContent=t;$('matMsg').style.color=bad?'#b91c1c':'';}
function matError(e){if(e.status===401)showLogin(e.message);else matMessage(e.message,true);}
function matSelectFilters(clear=false){
 const selected=matLevels.map(k=>clear?'':$('matFilter_'+k).value);
 let paths=matPaths;
 for(let i=0;i<matLevels.length;i++){
  const k=matLevels[i],sel=$('matFilter_'+k),box=$('matBox_'+k),map=new Map();
  for(const row of paths){const code=row['cod_'+k],label=String(row[k]??'').trim();if(code!=null&&Number(code)!==0&&label)map.set(String(code),label);}
  sel.replaceChildren(new Option('Todos',''));
  for(const [code,label] of [...map].sort((a,b)=>a[1].localeCompare(b[1],'pt-BR')))sel.append(new Option(label,code));
  sel.value=map.has(selected[i])?selected[i]:'';
  box.hidden=i>=2&&!map.size;
  if(sel.value)paths=paths.filter(row=>String(row['cod_'+k])===sel.value);
 }
}
function matCompanyName(code){return matCompanies.find(e=>String(e.cod_empresa)===String(code))?.nome||'Empresa '+code;}
async function matCompaniesLoad(){
 const companies=await request('/materiais/empresas');matCompanies=companies;return companies;
}
async function matCompanyChange(){
 const seq=++matCompanySeq;matSearchSeq++;matProduct=null;matPaths=[];matFilterLoaded=false;$('matForm').hidden=true;matSelectFilters(true);
 const empresa=$('matEmpresa').value;$('matFree').disabled=!empresa;
 $('matProducts').textContent=empresa?'Carregando filtros...':'Selecione a empresa.';$('matPrev').disabled=true;$('matNext').disabled=true;$('matPage').textContent='';
 if(!empresa)return;
 try{
 const paths=await request('/materiais/filtros?cod_empresa='+encodeURIComponent(empresa));
 if(seq!==matCompanySeq)return;
 matPaths=paths;matFilterLoaded=true;matSelectFilters(true);await matSearch();
 }catch(e){if(seq===matCompanySeq)matError(e);}
}
function matChoose(p){
 if(!$('matEmpresa').value||!matFilterLoaded)return;matProduct=p;$('matForm').hidden=false;$('matFormTitle').textContent='Registrar necessidade · OS #'+matOs.id;
 $('matType').value='MATERIAL';$('matType').disabled=!!p;$('matDesc').value=p?.descricao||'';$('matDesc').readOnly=!!p;
 $('matUnit').value=p?.unidade||'UN';$('matUnit').readOnly=!!p;
 $('matSelected').textContent=p?[matCompanyName($('matEmpresa').value),(p.cod_interno||''),p.descricao,'Disponível: '+matQty(p.disponivel)+' '+(p.unidade||'')].filter(Boolean).join(' · '):'Material não cadastrado ou serviço';
 $('matDest').replaceChildren(new Option('Solicitar compra','COMPRA'));
 if(p&&Number(p.disponivel)>0)$('matDest').append(new Option('Usar estoque (retirada pelo almoxarifado)','ESTOQUE'));
 $('matQuantity').value='1';$('matNeedDate').value=new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Sao_Paulo'}).format(new Date());$('matObs').value='';$('matForm').scrollIntoView({block:'nearest'});$('matQuantity').focus();
}
function matCatalogRender(data){
 const target=$('matProducts');target.replaceChildren();
 for(const p of data.itens){
  const card=osEl(target,'article',null,'mat-product');const left=osEl(card,'div');osEl(left,'strong',(p.cod_interno||p.cod_produto)+' · '+p.descricao);
  const path=matLevels.map(k=>p[k]).filter(x=>String(x??'').trim());if(path.length)osEl(left,'div',path.join(' / '),'os-meta');
  const stock=osEl(left,'div','Disponível: '+matQty(p.disponivel)+' '+(p.unidade||'')+' · Total: '+matQty(p.estoque)+' · Reservado: '+matQty(p.reservado),'mat-stock');stock.dataset.hasStock=String(Number(p.disponivel)>0);
  if(p.depositos?.length){const d=osEl(left,'details');osEl(d,'summary','Estoque por depósito');for(const x of p.depositos)osEl(d,'div',(x.nome||'Depósito '+x.codigo)+': '+matQty(x.disponivel)+' disponível · '+matQty(x.total)+' total · '+matQty(x.reservado)+' reservado','os-meta');}
  if(matOs&&hasPerm('materiais_solicitar')&&!osClosed(matOs)&&matOs.status!=='AGUARDANDO_VALIDACAO'){const b=osEl(card,'button','Selecionar');b.type='button';b.onclick=()=>matChoose(p);}
 }
 if(!data.itens.length)osEl(target,'div','Nenhum material encontrado.','os-meta');
 $('matPage').textContent='Página '+(Math.floor(matOffset/100)+1)+' · '+data.itens.length+' itens';$('matPrev').disabled=matOffset===0;$('matNext').disabled=!data.mais;
}
async function matSearch(reset=true){
 if(!$('matEmpresa').value||!matFilterLoaded)return;
 if(reset)matOffset=0;
 const seq=++matSearchSeq,params=new URLSearchParams({cod_empresa:$('matEmpresa').value,q:$('matQuery').value.trim(),offset:String(matOffset),disponivel:String($('matAvailable').checked)});
 for(const k of matLevels)if($('matFilter_'+k).value)params.set(k,$('matFilter_'+k).value);
 $('matProducts').textContent='Consultando CPS...';$('matPrev').disabled=true;$('matNext').disabled=true;
 try{const data=await request('/materiais/catalogo?'+params.toString());if(seq===matSearchSeq)matCatalogRender(data);}catch(e){if(seq===matSearchSeq){$('matProducts').textContent='';matError(e);}}
}
async function matCatalogOpen(o=null){
 matOs=o;matProduct=null;matMessage('');$('matForm').hidden=true;$('matFree').hidden=!o||!hasPerm('materiais_solicitar')||osClosed(o)||o.status==='AGUARDANDO_VALIDACAO';$('matCatalogTitle').textContent=o?'Materiais · OS #'+o.id:'Consulta de estoque CPS';
 $('matQuery').value='';$('matAvailable').checked=false;matPaths=[];matFilterLoaded=false;matCompanySeq++;matSearchSeq++;matSelectFilters(true);$('matEmpresa').replaceChildren(new Option('Selecione a empresa',''));$('matProducts').textContent='Carregando empresas...';$('matFree').disabled=true;$('matCatalogDialog').showModal();
 try{const companies=await matCompaniesLoad();for(const c of companies)$('matEmpresa').append(new Option(c.cod_empresa+' - '+c.nome,String(c.cod_empresa)));if(companies.length===1)$('matEmpresa').value=String(companies[0].cod_empresa);await matCompanyChange();}catch(e){matError(e);}
}
function matDate(v){return v?String(v).slice(0,10).split('-').reverse().join('/'):'—';}
const matCpsStages={'COM COTACAO':'Com cotação','COM ORDEM DE COMPRA':'Com ordem de compra','RECEBIDO':'Recebido','RECEBIDO PARCIAL':'Recebido parcialmente','CANCELADO':'Cancelado no CPS','SEM ITENS':'Sem itens no CPS','SEM CHAVE DE RASTREIO':'Sem chave de rastreio','SOLICITADO - SEM VINCULO DE COMPRA IDENTIFICADO':'Aguardando cotação / compra'};
function matCpsProgress(parent,x){
 if(!x)return;
 const details=osEl(parent,'div',null,'mat-cps-progress');
 const cot=x.cotacoes||[],ocs=x.ordens_compra||[];
 const steps=osEl(details,'div',null,'mat-cps-steps');
 osEl(steps,'span','SC #'+x.solicitacao,'mat-cps-step');
 for(const c of cot){const el=osEl(steps,'span','Cotação #'+c.cod_cotacao,'mat-cps-step mat-cps-quote');el.title=[c.status,c.fornecedor,matDate(c.dt_cotacao)].filter(Boolean).join(' · ');}
 const ocIds=new Set();
 for(const oc of ocs){const id=String(oc.cod_oc);if(ocIds.has(id))continue;ocIds.add(id);const active=ocs.some(v=>String(v.cod_oc)===id&&!v.cancelado);const el=osEl(steps,'span','OC #'+id+(active?'':' (cancelada)'),'mat-cps-step '+(active?'mat-cps-oc':'mat-cps-cancel'));el.title=[oc.status_oc,oc.fornecedor,matDate(oc.dt_oc)].filter(Boolean).join(' · ');}
 if(x.qtde_entregue!=null)osEl(steps,'span','Recebido '+matQty(x.qtde_entregue)+' / '+matQty(x.qtde)+' '+(x.unidade||''),'mat-cps-step '+(Number(x.qtde_entregue)>0?'mat-cps-oc':''));
 if(cot.length||ocs.length){const d=osEl(details,'details',null,'mat-cps-detail');osEl(d,'summary','Detalhes de compras');
  for(const c of cot)osEl(d,'div',['Cotação #'+c.cod_cotacao,matDate(c.dt_cotacao),c.status,c.fornecedor].filter(Boolean).join(' · '),'os-meta');
  for(const oc of ocs)osEl(d,'div',['OC #'+oc.cod_oc,oc.cancelado?'Cancelada':oc.status_oc,oc.fornecedor,'Quantidade vinculada: '+matQty(oc.qtde_vinculada),oc.qtde_entregue_vinculada==null?'':'Recebida: '+matQty(oc.qtde_entregue_vinculada),oc.dt_prevista?'Previsão: '+matDate(oc.dt_prevista):''].filter(Boolean).join(' · '),'os-meta');
 }
}
function matExcluded(n){return n.status==='CANCELADA'&&n.motivo==='Excluida do PCM apos falha de integracao';}
function matCanExclude(n){return hasPerm('materiais_aprovar')&&n.status==='APROVADA_PENDENTE_CPS'&&n.destino==='COMPRA'&&!!n.integracao_erro&&n.cps_solicitacao==null&&n.integracao_tentativa_em==null;}
function matExcludeButton(parent,n,refresh,cls='secondary'){
 if(!matCanExclude(n))return;
 const b=osEl(parent,'button','Excluir',cls+' mat-exclude');b.type='button';b.title='Excluir pendência de integração sem SC gerada';
 b.onclick=async()=>{if(!confirm('Excluir a necessidade #'+n.id+' do PCM? Esta ação não altera o CPS e mantém o registro no histórico.'))return;b.disabled=true;try{await request('/materiais/necessidades/'+n.id+'/excluir-falha',{method:'POST'});await refresh();}catch(e){if(e.status===401)showLogin(e.message);else alert(e.message);}finally{b.disabled=false;}};
}
function matRow(parent,n,refresh,inOS=false){
 const row=osEl(parent,'article',null,'mat-product');const left=osEl(row,'div');osEl(left,'strong',(inOS?'':'OS #'+n.os_id+' · ')+(n.cod_interno?n.cod_interno+' · ':'')+n.descricao);
 osEl(left,'div',matCompanyName(n.cod_empresa)+' · '+matQty(n.quantidade)+' '+n.unidade+' · '+(n.destino==='ESTOQUE'?'Usar estoque':'Compra')+' · Necessidade: '+matDate(n.necessidade_em),'os-meta');
 const x=n.rastreio_cps;const st=osEl(left,'div',x?(matCpsStages[x.etapa_rastreio]||x.etapa_rastreio):(matStates[n.status]||n.status),'mat-state');st.dataset.state=n.status;if(x)st.dataset.cpsStage=x.etapa_rastreio;
 osEl(left,'div','Solicitado por '+n.criado_nome+' · '+osDate(n.criado_em)+(n.revisado_nome?' · Revisado por '+n.revisado_nome:''),'os-meta');
 if(n.observacao)osEl(left,'div',n.observacao,'ch-desc');if(n.motivo)osEl(left,'div',n.motivo,'ch-desc');
 if(n.status==='AGUARDANDO_ALMOXARIFADO')osEl(left,'div','Solicitar saída avulsa no CPS, informando OS '+n.os_id+' no campo U_OS_MANUTENCAO. Não é uma reserva nem uma baixa.','os-meta');
 if(n.status==='APROVADA_PENDENTE_CPS')osEl(left,'div',n.integracao_erro||'Aprovada no PCM. Aguardando envio ao CPS.','os-meta');
 if(x)matCpsProgress(left,x);else if(n.cps_solicitacao)osEl(left,'div','SC #'+n.cps_solicitacao,'os-meta');if(n.rastreio_erro)osEl(left,'div',n.rastreio_erro,'os-meta');
 const actions=osEl(row,'div',null,'mat-actions');
 matExcludeButton(actions,n,refresh);
 if(n.status==='APROVADA_PENDENTE_CPS'&&hasPerm('materiais_aprovar')){const b=osEl(actions,'button','Enviar ao CPS','secondary');b.type='button';b.onclick=async()=>{b.disabled=true;try{const r=await request('/materiais/necessidades/'+n.id+'/enviar-cps',{method:'POST'});await refresh();if(r.erro)alert(r.erro);else if(r.cps_solicitacao)alert('SC #'+r.cps_solicitacao+' gerada no CPS.');}catch(e){alert(e.message);}finally{b.disabled=false;}};}
 if(n.status==='PENDENTE'&&!['FINALIZADA','CANCELADA'].includes(n.os_status)){
  if(hasPerm('materiais_aprovar')){const b=osEl(actions,'button','Conferir');b.type='button';b.onclick=()=>matReview(n,refresh);}
  else if(n.criado_por===currentUser?.id&&hasPerm('materiais_solicitar')){const b=osEl(actions,'button','Cancelar','secondary');b.type='button';b.onclick=async()=>{const motivo=prompt('Motivo do cancelamento:');if(!motivo?.trim())return;b.disabled=true;try{await request('/materiais/necessidades/'+n.id,planJSON({acao:'CANCELAR',motivo},'PATCH'));await refresh();}catch(e){alert(e.message);}finally{b.disabled=false;}};}
 }
}
let matReviewRow=null,matReviewRefresh=null;
function matReview(n,refresh){
 matReviewRow=n;matReviewRefresh=refresh;$('matReviewTitle').textContent='Conferir necessidade #'+n.id;$('matReviewDesc').textContent='OS #'+n.os_id+' · '+matCompanyName(n.cod_empresa)+' · '+n.descricao+' · '+n.unidade;
 $('matReviewQty').value=n.quantidade;$('matReviewDate').value=n.necessidade_em;$('matReviewDest').replaceChildren(new Option('Solicitar compra','COMPRA'));
 if(n.tipo==='MATERIAL'&&n.cod_produto)$('matReviewDest').append(new Option('Usar estoque','ESTOQUE'));
 $('matReviewDest').value=n.destino;$('matReviewReason').value='';$('matReviewMsg').textContent='';$('matReviewDialog').showModal();
}
async function matReviewSave(acao){
 const n=matReviewRow;if(!n)return;
 if(acao==='APROVAR'&&!$('matReviewForm').reportValidity())return;
 const motivo=$('matReviewReason').value.trim();if(acao==='REJEITAR'&&!motivo){$('matReviewMsg').textContent='Informe o motivo da rejeição.';return;}
 $('matApprove').disabled=true;$('matReject').disabled=true;
 try{const r=await request('/materiais/necessidades/'+n.id,planJSON({acao,quantidade:acao==='APROVAR'?$('matReviewQty').value:null,destino:$('matReviewDest').value,necessidade_em:$('matReviewDate').value,motivo},'PATCH'));$('matReviewDialog').close();await matReviewRefresh?.();if(r.erro)alert('Aprovada no PCM, mas não enviada ao CPS: '+r.erro);else if(r.cps_solicitacao)alert('SC #'+r.cps_solicitacao+' gerada no CPS.');}catch(e){$('matReviewMsg').textContent=e.message;}finally{$('matApprove').disabled=false;$('matReject').disabled=false;}
}
async function matOsSection(box,o){
 if(!hasPerm('materiais_ver'))return;
 const actions=osEl(box,'div',null,'actions mat-os-actions');
 const b=osEl(actions,'button',hasPerm('materiais_solicitar')&&!osClosed(o)&&o.status!=='AGUARDANDO_VALIDACAO'?'Solicitar material / serviço':'Consultar estoque','secondary');b.type='button';b.onclick=()=>matCatalogOpen(o);
 const reload=osEl(actions,'button','Atualizar','secondary');reload.type='button';
 const target=osEl(box,'div');const hist=osEl(box,'div');const archived=['CANCELADA','REJEITADA'];
 function section(parent,title,open){const d=osEl(parent,'details',null,'mat-os-group');d.open=open;osEl(d,'summary',title);return d;}
 const refresh=async()=>{
  const wasArchived=target.querySelector('details')?.open||false;
  target.replaceChildren();target.textContent='Carregando necessidades...';reload.disabled=true;
  try{
   if(!matCompanies.length)await matCompaniesLoad();
   const rows=await request('/materiais/necessidades?os_id='+o.id);
   target.replaceChildren();const active=rows.filter(n=>!archived.includes(n.status)),old=rows.filter(n=>archived.includes(n.status));
   const title=osEl(target,'div',null,'mat-os-sectiontitle');osEl(title,'strong','Necessidades');osEl(title,'span',String(active.length),'os-tab-count');
   const pending=active.filter(n=>n.status==='PENDENTE'||n.status==='APROVADA_PENDENTE_CPS').length;
   const tab=$('osDetailTabs')?.querySelector('[data-tab="materiais"]');
   if(tab&&box.isConnected){let count=tab.querySelector('.os-tab-count');if(!count)count=osEl(tab,'span',null,'os-tab-count');count.textContent=String(active.length);count.title=pending+' pendentes de aprovação ou integração';}
   for(const n of active)matRow(target,n,refresh,true);
   if(!active.length)osEl(target,'div','Nenhuma necessidade ativa.','os-meta');
   if(old.length){const d=section(target,'Canceladas / rejeitadas ('+old.length+')',wasArchived);for(const n of old)matRow(d,n,refresh,true);}
  }catch(e){target.textContent=e.message;}
  const opened=[...hist.querySelectorAll('details')].map(d=>d.open);
  hist.replaceChildren();
  try{
   const data=await request('/os/'+o.id+'/materiais/cps');
   const sc=section(hist,'Solicitações no CPS ('+new Set(data.solicitacoes.map(x=>x.cod_empresa+':'+x.solicitacao)).size+')',opened[0]??false);
   for(const x of data.solicitacoes){
    const r=osEl(sc,'div',null,'mat-os-cps-row');osEl(r,'strong','SC #'+x.solicitacao+' · '+(x.descricao||x.cod_interno||''));
    osEl(r,'div',matCompanyName(x.cod_empresa)+' · '+matQty(x.qtde)+' '+(x.unidade||'')+' · '+(matCpsStages[x.etapa_rastreio]||x.situacao||x.status||''),'os-meta');if(x.etapa_rastreio)matCpsProgress(r,x);
   }
   if(!data.solicitacoes.length)osEl(sc,'div','Nenhuma SC vinculada.','os-meta');
   const saidas=section(hist,'Saídas avulsas no CPS ('+new Set(data.saidas.map(x=>x.cod_empresa+':'+x.saida)).size+')',opened[1]??false);
   for(const x of data.saidas){
    const r=osEl(saidas,'div',null,'mat-os-cps-row');osEl(r,'strong','Saída #'+x.saida+' · '+(x.descricao||x.cod_interno));
    osEl(r,'div',matCompanyName(x.cod_empresa)+' · '+matQty(x.qtde)+' '+(x.unidade||'')+' · '+(Number(x.estoque_baixado)===1?'Baixada':'Não baixada')+' · '+matDate(x.dt_efetiva||x.data)+' · '+(x.funcionario_retirou||''),'os-meta');
    if(x.vl_custo_total!=null)osEl(r,'div','Custo: '+Number(x.vl_custo_total).toLocaleString('pt-BR',{style:'currency',currency:'BRL'}),'os-meta');
   }
   if(!data.saidas.length)osEl(saidas,'div','Nenhuma saída vinculada.','os-meta');
  }catch(e){osEl(hist,'div','CPS: '+e.message,'os-meta');}
  finally{reload.disabled=false;}
 };
 reload.onclick=refresh;matReturn=refresh;await refresh();
}
async function matQueue(){
 $('matQueueRows').textContent='Carregando...';try{if(!matCompanies.length)await matCompaniesLoad();const rows=await request('/materiais/necessidades');const q=$('matQueueSearch').value.toLowerCase(),status=$('matQueueStatus').value,empresa=$('matQueueEmpresa').value;const target=$('matQueueRows');target.replaceChildren();for(const n of rows.filter(n=>(!empresa||String(n.cod_empresa)===empresa)&&(!status?!matExcluded(n):n.status===status)&&[n.os_id,n.descricao,n.cod_interno,n.os_titulo,n.criado_nome,matCompanyName(n.cod_empresa),n.cps_solicitacao,n.rastreio_cps?.etapa_rastreio,...(n.rastreio_cps?.cotacoes||[]).map(c=>c.cod_cotacao),...(n.rastreio_cps?.ordens_compra||[]).map(o=>o.cod_oc)].some(v=>String(v??'').toLowerCase().includes(q))))matRow(target,n,matQueue);if(!target.children.length)osEl(target,'div','Nenhuma necessidade encontrada.','os-meta');}catch(e){$('matQueueRows').textContent=e.message;}
}

let matMode='necessidades',mgRows=[],mgSeq=0,mgPage=0,mgSort='prazo',mgDir=1;
const mgLabels={PENDENTE:'Aguardando aprovação',APROVADA_PENDENTE_CPS:'Pendente de envio ao CPS',SEM_RASTREIO:'Sem rastreio confirmado',SOLICITADO:'Aguardando cotação',COTACAO:'Em cotação',OC:'Com ordem de compra',PARCIAL:'Recebido parcialmente',RECEBIDO:'Recebido',CANCELADO:'Cancelado',REJEITADO:'Rejeitado'};
const mgFinal=new Set(['RECEBIDO','CANCELADO','REJEITADO']);
function mgStage(n){
 if(n.status==='PENDENTE')return 'PENDENTE';
 if(n.status==='APROVADA_PENDENTE_CPS')return 'APROVADA_PENDENTE_CPS';
 if(n.status==='CANCELADA')return 'CANCELADO';
 if(n.status==='REJEITADA')return 'REJEITADO';
 if(n.status!=='ENVIADA_CPS')return 'SEM_RASTREIO';
 const x=n.rastreio_cps;
 if(!x||n.rastreio_erro)return 'SEM_RASTREIO';
 return ({'COM COTACAO':'COTACAO','COM ORDEM DE COMPRA':'OC','RECEBIDO PARCIAL':'PARCIAL','RECEBIDO':'RECEBIDO','CANCELADO':'CANCELADO','SOLICITADO - SEM VINCULO DE COMPRA IDENTIFICADO':'SOLICITADO'})[x.etapa_rastreio]||'SEM_RASTREIO';
}
function mgDateOnly(v){return v?String(v).slice(0,10):'';}
function mgToday(){return new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Sao_Paulo'}).format(new Date());}
function mgDays(a,b){return Math.round((Date.parse(a+'T00:00:00Z')-Date.parse(b+'T00:00:00Z'))/86400000);}
function mgData(n,today){
 const x=n.rastreio_cps||{},stage=mgStage(n),cot=x.cotacoes||[],ocs=x.ordens_compra||[];
 const active=ocs.filter(o=>!o.cancelado),openOC=active.filter(o=>o.qtde_entregue_vinculada==null||o.qtde_vinculada==null||Number(o.qtde_entregue_vinculada)<Number(o.qtde_vinculada));
 const dates=[...new Set(openOC.map(o=>mgDateOnly(o.dt_prevista)).filter(Boolean))].sort();
 const need=mgDateOnly(n.necessidade_em),prev=dates[0]||mgDateOnly(x.dt_prevista_entrega);
 const open=!mgFinal.has(stage),late=open&&!!need&&need<today;
 const suppliers=[...new Set([...active,...cot].map(o=>String(o.fornecedor??'').trim()).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'pt-BR'));
 return {n,x,stage,cot,ocs,suppliers,need,prev,dates,open,late,lateDays:late?mgDays(today,need):0,ocLate:open&&openOC.some(o=>o.dt_prevista&&mgDateOnly(o.dt_prevista)<today)};
}
function mgSetMode(mode){
 matMode=mode;const management=mode==='gestao';
 $('matQueuePanel').hidden=management;$('matMgmtPanel').hidden=!management;
 $('matTabQueue').setAttribute('aria-selected',String(!management));$('matTabMgmt').setAttribute('aria-selected',String(management));
 if(management)mgLoad();else matQueue();
}
function mgOptions(sel,values,first){
 const old=sel.value;sel.replaceChildren(new Option(first,''));
 for(const [v,label] of values)sel.append(new Option(label,String(v)));
 if([...sel.options].some(o=>o.value===old))sel.value=old;
}
async function mgLoad(){
 const seq=++mgSeq;$('matMgmtMsg').textContent='Consultando compras no CPS...';$('matMgmtMsg').style.color='';$('matMgmtReload').disabled=true;
 try{
  if(!matCompanies.length)await matCompaniesLoad();
  const rows=await request('/materiais/necessidades');
  if(seq!==mgSeq||matMode!=='gestao'||$('matView').hidden)return;
  mgRows=rows.filter(n=>n.destino==='COMPRA');mgPage=0;
  const companies=new Map(matCompanies.map(c=>[String(c.cod_empresa),c.cod_empresa+' - '+c.nome]));
  for(const n of mgRows)if(!companies.has(String(n.cod_empresa)))companies.set(String(n.cod_empresa),matCompanyName(n.cod_empresa));
  mgOptions($('matMgmtEmpresa'),[...companies],'Todas as empresas');
  const suppliers=[...new Set(mgRows.flatMap(n=>mgData(n,mgToday()).suppliers))].sort((a,b)=>a.localeCompare(b,'pt-BR'));
  mgOptions($('matMgmtSupplier'),suppliers.map(s=>[s,s]),'Todos os fornecedores');
  $('matMgmtMsg').textContent='Atualizado em '+new Date().toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo'});
  mgRender();
 }catch(e){if(seq!==mgSeq)return;if(e.status===401){showLogin(e.message);return;}$('matMgmtMsg').textContent='Não foi possível atualizar: '+e.message;$('matMgmtMsg').style.color='#b91c1c';}
 finally{if(seq===mgSeq)$('matMgmtReload').disabled=false;}
}
function mgBase(){
 const q=$('matMgmtSearch').value.trim().toLowerCase(),empresa=$('matMgmtEmpresa').value,from=$('matMgmtFrom').value,to=$('matMgmtTo').value,supplier=$('matMgmtSupplier').value,today=mgToday();
 return mgRows.map(n=>mgData(n,today)).filter(d=>{
  const n=d.n;
  return (!empresa||String(n.cod_empresa)===empresa)&&(!from||d.need&&d.need>=from)&&(!to||d.need&&d.need<=to)&&(!supplier||d.suppliers.includes(supplier))&&
  (!q||[n.os_id,'OS #'+n.os_id,n.id,n.os_titulo,n.descricao,n.cod_interno,n.criado_nome,matCompanyName(n.cod_empresa),n.cps_solicitacao,'SC #'+n.cps_solicitacao,mgLabels[d.stage],...d.suppliers,...d.cot.flatMap(c=>[c.cod_cotacao,'Cotação #'+c.cod_cotacao]),...d.ocs.flatMap(o=>[o.cod_oc,'OC #'+o.cod_oc])].some(v=>String(v??'').toLowerCase().includes(q)));
 });
}
function mgMatch(d,stage){return !stage&&!matExcluded(d.n)||stage==='ABERTAS'&&d.open||stage==='ATRASADAS'&&d.late||stage==='OC_ATRASADA'&&d.ocLate||stage===d.stage;}
function mgCards(base){
 const host=$('matMgmtKpis');host.replaceChildren();const sel=$('matMgmtStage').value;
 const cards=[['ABERTAS','Em aberto',base.filter(d=>d.open).length,'blue'],['PENDENTE','Aguardando aprovação',base.filter(d=>d.stage==='PENDENTE').length,'amber'],['SOLICITADO','Aguardando cotação',base.filter(d=>d.stage==='SOLICITADO').length,'blue'],['COTACAO','Em cotação',base.filter(d=>d.stage==='COTACAO').length,'amber'],['OC','Com OC',base.filter(d=>d.stage==='OC').length,'green'],['PARCIAL','Recebido parcial',base.filter(d=>d.stage==='PARCIAL').length,'green'],['RECEBIDO','Recebido',base.filter(d=>d.stage==='RECEBIDO').length,'green'],['ATRASADAS','Necessidade vencida',base.filter(d=>d.late).length,'red']];
 for(const [key,label,count,color] of cards){const b=osEl(host,'button',null,'mg-kpi');b.type='button';b.dataset.color=color;b.setAttribute('aria-pressed',String(sel===key));osEl(b,'span',label);osEl(b,'strong',String(count));b.onclick=()=>{$('matMgmtStage').value=sel===key?'':key;mgPage=0;mgRender();};}
}
function mgCell(tr,value,cls=''){return osEl(tr,'td',value,cls);}
function mgSortVal(d,k){
 const n=d.n;switch(k){case 'os':return Number(n.os_id);case 'empresa':return matCompanyName(n.cod_empresa);case 'material':return String(n.descricao||'');case 'etapa':return mgLabels[d.stage];case 'necessidade':return d.need||'9999';case 'previsao':return d.prev||'9999';case 'sc':return Number(n.cps_solicitacao||0);case 'prazo':return d.late?0:d.ocLate?1:2;default:return 0;}
}
function mgRender(){
 const base=mgBase();mgCards(base);
 const stage=$('matMgmtStage').value;const filtered=base.filter(d=>mgMatch(d,stage));
 filtered.sort((a,b)=>{const x=mgSortVal(a,mgSort),y=mgSortVal(b,mgSort);const cmp=typeof x==='number'?x-y:String(x).localeCompare(String(y),'pt-BR',{numeric:true});return mgDir*cmp||String(a.need||'9999').localeCompare(String(b.need||'9999'))||Number(b.n.id)-Number(a.n.id);});
 const table=$('matMgmtRows');table.replaceChildren();const size=100;mgPage=Math.min(mgPage,Math.max(0,Math.ceil(filtered.length/size)-1));
 for(const d of filtered.slice(mgPage*size,(mgPage+1)*size)){
  const {n,x}=d;const tr=table.insertRow();if(d.late)tr.className='mg-overdue';
  const os=mgCell(tr,null,'mg-nowrap');const link=osEl(os,'button','#'+n.os_id,'mg-link');link.type='button';link.title=n.os_titulo||'Abrir OS';link.onclick=()=>osOpen(n.os_id);
  const emp=mgCell(tr,matCompanyName(n.cod_empresa),'mg-company');emp.title=matCompanyName(n.cod_empresa);
  const item=mgCell(tr,null,'mg-item');osEl(item,'strong',n.descricao);osEl(item,'div',[n.cod_interno,n.tipo,n.criado_nome].filter(Boolean).join(' · '),'os-meta');if(n.os_titulo)osEl(item,'div',n.os_titulo,'os-meta');
  const status=mgCell(tr,null);const badge=osEl(status,'span',mgLabels[d.stage],'mg-state');badge.dataset.stage=d.stage;
  if(n.integracao_erro&&!matExcluded(n))osEl(status,'div',n.integracao_erro,'mg-error');if(n.rastreio_erro)osEl(status,'div',n.rastreio_erro,'mg-error');
  if(d.stage==='PENDENTE'&&hasPerm('materiais_aprovar')&&!['FINALIZADA','CANCELADA'].includes(n.os_status)){const b=osEl(status,'button','Conferir','mg-link');b.type='button';b.onclick=()=>matReview(n,mgLoad);}
  if(d.stage==='APROVADA_PENDENTE_CPS'&&hasPerm('materiais_aprovar')){const b=osEl(status,'button','Enviar ao CPS','mg-link');b.type='button';b.onclick=async()=>{b.disabled=true;try{const r=await request('/materiais/necessidades/'+n.id+'/enviar-cps',{method:'POST'});await mgLoad();if(r.erro)alert(r.erro);}catch(e){alert(e.message);}finally{b.disabled=false;}};}
  matExcludeButton(status,n,mgLoad,'mg-link');
  mgCell(tr,matQty(x.qtde??n.quantidade)+' '+(x.unidade||n.unidade),'mg-nowrap');
  mgCell(tr,x.qtde_entregue==null?'—':matQty(x.qtde_entregue)+' '+(x.unidade||n.unidade),'mg-nowrap');
  const need=mgCell(tr,matDate(d.need),'mg-nowrap');if(d.late)osEl(need,'div',d.lateDays+' d em atraso','mg-error');
  const prev=mgCell(tr,matDate(d.prev),'mg-nowrap');if(d.ocLate)osEl(prev,'div','OC em atraso','mg-error');if(d.dates.length>1)osEl(prev,'div','+'+(d.dates.length-1)+' data(s)','os-meta');
  mgCell(tr,n.cps_solicitacao?'#'+n.cps_solicitacao:'—','mg-nowrap');
  const quotes=mgCell(tr,null,'mg-nowrap');for(const c of [...new Set(d.cot.map(c=>c.cod_cotacao))])osEl(quotes,'div','#'+c);if(!d.cot.length)quotes.textContent='—';
  const orders=mgCell(tr,null,'mg-nowrap');for(const id of [...new Set(d.ocs.map(o=>o.cod_oc))]){const active=d.ocs.some(o=>o.cod_oc===id&&!o.cancelado);osEl(orders,'div','#'+id+(active?'':' (cancelada)'),active?'':'os-meta');}if(!d.ocs.length)orders.textContent='—';
  const supplier=mgCell(tr,d.suppliers.join(' / ')||'—','mg-company');supplier.title=d.suppliers.join(' / ');
  const more=mgCell(tr,null);const detail=osEl(more,'button','Detalhes','mg-link');detail.type='button';detail.setAttribute('aria-expanded','false');const detailRow=table.insertRow();detailRow.hidden=true;detailRow.className='mg-detail-row';const cell=detailRow.insertCell();cell.colSpan=13;
  matRow(cell,n,mgLoad,true);detail.onclick=()=>{detailRow.hidden=!detailRow.hidden;detail.setAttribute('aria-expanded',String(!detailRow.hidden));detail.textContent=detailRow.hidden?'Detalhes':'Ocultar';};
 }
 if(!filtered.length){const tr=table.insertRow();const td=mgCell(tr,'Nenhuma compra encontrada.');td.colSpan=13;}
 $('matMgmtTotal').textContent=filtered.length+' necessidade(s) de compra · '+base.filter(d=>d.stage==='SEM_RASTREIO').length+' sem rastreio confirmado';
 $('matMgmtPage').textContent='Página '+(mgPage+1)+' de '+Math.max(1,Math.ceil(filtered.length/size));
 $('matMgmtPrev').disabled=mgPage===0;$('matMgmtNext').disabled=(mgPage+1)*size>=filtered.length;
 for(const b of $('matMgmtTable').querySelectorAll('[data-mg-sort]')){const active=b.dataset.mgSort===mgSort;b.parentElement.setAttribute('aria-sort',active?(mgDir===1?'ascending':'descending'):'none');b.dataset.dir=active?(mgDir===1?'asc':'desc'):'';}
}
function mgInit(){
 $('matTabQueue').onclick=()=>mgSetMode('necessidades');$('matTabMgmt').onclick=()=>mgSetMode('gestao');$('matMgmtReload').onclick=mgLoad;
 for(const id of ['matMgmtSearch','matMgmtEmpresa','matMgmtFrom','matMgmtTo','matMgmtSupplier','matMgmtStage'])$(id).addEventListener(id==='matMgmtSearch'?'input':'change',()=>{mgPage=0;mgRender();});
 $('matMgmtClear').onclick=()=>{for(const id of ['matMgmtSearch','matMgmtEmpresa','matMgmtFrom','matMgmtTo','matMgmtSupplier'])$(id).value='';$('matMgmtStage').value='ABERTAS';mgPage=0;mgSort='prazo';mgDir=1;mgRender();};
 $('matMgmtPrev').onclick=()=>{mgPage=Math.max(0,mgPage-1);mgRender();};$('matMgmtNext').onclick=()=>{mgPage++;mgRender();};
 for(const b of $('matMgmtTable').querySelectorAll('[data-mg-sort]'))b.onclick=()=>{const key=b.dataset.mgSort;if(mgSort===key)mgDir*=-1;else{mgSort=key;mgDir=1;}mgPage=0;mgRender();};
}

function matInit(){
 mgInit();
 $('openMaterials').onclick=()=>{$('home').hidden=true;$('matView').hidden=false;matMode='necessidades';$('matQueuePanel').hidden=false;$('matMgmtPanel').hidden=true;$('matTabQueue').setAttribute('aria-selected','true');$('matTabMgmt').setAttribute('aria-selected','false');$('matQueueStatus').value=hasPerm('materiais_aprovar')?'PENDENTE':'';$('matQueueEmpresa').replaceChildren(new Option('Todas',''));matCompaniesLoad().then(rows=>{for(const e of rows)$('matQueueEmpresa').append(new Option(e.cod_empresa+' - '+e.nome,String(e.cod_empresa)));return matQueue();}).catch(e=>{$('matQueueRows').textContent=e.message;});};
 $('matBack').onclick=()=>{mgSeq++;$('matView').hidden=true;$('home').hidden=false;};$('matQueueRefresh').onclick=matQueue;$('matQueueStatus').onchange=matQueue;$('matQueueEmpresa').onchange=matQueue;$('matEmpresa').onchange=matCompanyChange;$('matQueueSearch').onchange=matQueue;
 $('matOpenCatalog').onclick=()=>matCatalogOpen();$('matClose').onclick=()=>$('matCatalogDialog').close();$('matFree').onclick=()=>matChoose(null);$('matCancel').onclick=()=>$('matForm').hidden=true;
 $('matQuery').oninput=()=>{clearTimeout(matTimer);matTimer=setTimeout(()=>matSearch(),350);};$('matAvailable').onchange=()=>matSearch();
 for(const k of matLevels)$('matFilter_'+k).onchange=()=>{let after=false;for(const j of matLevels){if(after)$('matFilter_'+j).value='';if(j===k)after=true;}matSelectFilters();matSearch();};
 $('matClear').onclick=()=>{$('matQuery').value='';$('matAvailable').checked=false;matSelectFilters(true);matSearch();};$('matPrev').onclick=()=>{matOffset=Math.max(0,matOffset-100);matSearch(false);};$('matNext').onclick=()=>{matOffset+=100;matSearch(false);};
 $('matType').onchange=()=>{$('matDest').value='COMPRA';};
 $('matForm').onsubmit=async e=>{e.preventDefault();const o=matOs;if(!o||!$('matEmpresa').value)return;const p=matProduct;const empresa=Number($('matEmpresa').value);$('matSave').disabled=true;$('matEmpresa').disabled=true;try{await request('/os/'+o.id+'/materiais',planJSON({cod_empresa:empresa,tipo:$('matType').value,cod_produto:p?.cod_produto??null,descricao:$('matDesc').value.trim(),unidade:$('matUnit').value.trim(),quantidade:$('matQuantity').value,destino:$('matDest').value,necessidade_em:$('matNeedDate').value,observacao:$('matObs').value.trim()||null}));$('matForm').hidden=true;matMessage('Necessidade registrada. Aguardando aprovação.');if(matReturn)await matReturn();}catch(err){matError(err);}finally{$('matSave').disabled=false;$('matEmpresa').disabled=false;}};
 $('matReviewForm').onsubmit=e=>{e.preventDefault();matReviewSave('APROVAR');};$('matReject').onclick=()=>matReviewSave('REJEITAR');$('matReviewClose').onclick=()=>$('matReviewDialog').close();
}
