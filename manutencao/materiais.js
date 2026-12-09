
const matLevels=['familia','grupo',...Array.from({length:7},(_,i)=>'subgrupo'+(i+1))];
let matPaths=[],matOs=null,matProduct=null,matOffset=0,matSearchSeq=0,matFilterLoaded=false,matTimer=null,matReturn=null;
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
async function matFilters(){
 if(!matFilterLoaded){matPaths=await request('/materiais/filtros');matFilterLoaded=true;}
 matSelectFilters();
}
function matChoose(p){
 matProduct=p;$('matForm').hidden=false;$('matFormTitle').textContent='Registrar necessidade · OS #'+matOs.id;
 $('matType').value='MATERIAL';$('matType').disabled=!!p;$('matDesc').value=p?.descricao||'';$('matDesc').readOnly=!!p;
 $('matUnit').value=p?.unidade||'UN';$('matUnit').readOnly=!!p;
 $('matSelected').textContent=p?[(p.cod_interno||''),p.descricao,'Disponível: '+matQty(p.disponivel)+' '+(p.unidade||'')].filter(Boolean).join(' · '):'Material não cadastrado ou serviço';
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
 if(reset)matOffset=0;
 const seq=++matSearchSeq,params=new URLSearchParams({q:$('matQuery').value.trim(),offset:String(matOffset),disponivel:String($('matAvailable').checked)});
 for(const k of matLevels)if($('matFilter_'+k).value)params.set(k,$('matFilter_'+k).value);
 $('matProducts').textContent='Consultando CPS...';$('matPrev').disabled=true;$('matNext').disabled=true;
 try{const data=await request('/materiais/catalogo?'+params.toString());if(seq===matSearchSeq)matCatalogRender(data);}catch(e){if(seq===matSearchSeq){$('matProducts').textContent='';matError(e);}}
}
async function matCatalogOpen(o=null){
 matOs=o;matProduct=null;matMessage('');$('matForm').hidden=true;$('matFree').hidden=!o||!hasPerm('materiais_solicitar')||osClosed(o)||o.status==='AGUARDANDO_VALIDACAO';$('matCatalogTitle').textContent=o?'Materiais · OS #'+o.id:'Consulta de estoque CPS';
 $('matQuery').value='';$('matAvailable').checked=false;matSelectFilters(true);$('matCatalogDialog').showModal();
 try{await matFilters();await matSearch();}catch(e){matError(e);}
}
function matDate(v){return v?String(v).slice(0,10).split('-').reverse().join('/'):'—';}
function matRow(parent,n,refresh){
 const row=osEl(parent,'article',null,'mat-product');const left=osEl(row,'div');osEl(left,'strong','OS #'+n.os_id+' · '+(n.cod_interno?n.cod_interno+' · ':'')+n.descricao);
 osEl(left,'div',matQty(n.quantidade)+' '+n.unidade+' · '+(n.destino==='ESTOQUE'?'Usar estoque':'Compra')+' · Necessidade: '+matDate(n.necessidade_em),'os-meta');
 const st=osEl(left,'div',matStates[n.status]||n.status,'mat-state');st.dataset.state=n.status;
 osEl(left,'div','Solicitado por '+n.criado_nome+' · '+osDate(n.criado_em)+(n.revisado_nome?' · Revisado por '+n.revisado_nome:''),'os-meta');
 if(n.observacao)osEl(left,'div',n.observacao,'ch-desc');if(n.motivo)osEl(left,'div',n.motivo,'ch-desc');
 if(n.status==='AGUARDANDO_ALMOXARIFADO')osEl(left,'div','Solicitar saída avulsa no CPS, informando OS '+n.os_id+' no campo U_OS_MANUTENCAO. Não é uma reserva nem uma baixa.','os-meta');
 if(n.status==='APROVADA_PENDENTE_CPS')osEl(left,'div',n.integracao_erro||'Aprovada no PCM. Aguardando envio ao CPS.','os-meta');
 if(n.cps_solicitacao)osEl(left,'div','SC #'+n.cps_solicitacao,'os-meta');
 const actions=osEl(row,'div',null,'mat-actions');
 if(n.status==='APROVADA_PENDENTE_CPS'&&hasPerm('materiais_aprovar')){const b=osEl(actions,'button','Enviar ao CPS','secondary');b.type='button';b.onclick=async()=>{b.disabled=true;try{const r=await request('/materiais/necessidades/'+n.id+'/enviar-cps',{method:'POST'});await refresh();if(r.erro)alert(r.erro);else if(r.cps_solicitacao)alert('SC #'+r.cps_solicitacao+' gerada no CPS.');}catch(e){alert(e.message);}finally{b.disabled=false;}};}
 if(n.status==='PENDENTE'&&!['FINALIZADA','CANCELADA'].includes(n.os_status)){
  if(hasPerm('materiais_aprovar')){const b=osEl(actions,'button','Conferir');b.type='button';b.onclick=()=>matReview(n,refresh);}
  else if(n.criado_por===currentUser?.id&&hasPerm('materiais_solicitar')){const b=osEl(actions,'button','Cancelar','secondary');b.type='button';b.onclick=async()=>{const motivo=prompt('Motivo do cancelamento:');if(!motivo?.trim())return;b.disabled=true;try{await request('/materiais/necessidades/'+n.id,planJSON({acao:'CANCELAR',motivo},'PATCH'));await refresh();}catch(e){alert(e.message);}finally{b.disabled=false;}};}
 }
}
let matReviewRow=null,matReviewRefresh=null;
function matReview(n,refresh){
 matReviewRow=n;matReviewRefresh=refresh;$('matReviewTitle').textContent='Conferir necessidade #'+n.id;$('matReviewDesc').textContent='OS #'+n.os_id+' · '+n.descricao+' · '+n.unidade;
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
 osEl(box,'h3','Materiais, estoque e compras');const actions=osEl(box,'div',null,'actions');
 const b=osEl(actions,'button',hasPerm('materiais_solicitar')&&!osClosed(o)&&o.status!=='AGUARDANDO_VALIDACAO'?'Solicitar material / serviço':'Consultar estoque','secondary');b.type='button';b.onclick=()=>matCatalogOpen(o);
 const target=osEl(box,'div');const hist=osEl(box,'div');const refresh=async()=>{target.replaceChildren();try{const rows=await request('/materiais/necessidades?os_id='+o.id);for(const n of rows)matRow(target,n,refresh);if(!rows.length)osEl(target,'div','Nenhuma necessidade registrada.','os-meta');}catch(e){osEl(target,'div',e.message,'os-meta');}
 hist.replaceChildren();try{const data=await request('/os/'+o.id+'/materiais/cps');osEl(hist,'h4','Solicitações no CPS');for(const x of data.solicitacoes){const r=osEl(hist,'div',null,'os-line');osEl(r,'strong','SC #'+x.solicitacao+' · '+x.descricao);osEl(r,'div',matQty(x.qtde)+' '+(x.unidade||'')+' · '+(x.situacao||x.status||'')+' · Entregue: '+(x.qtde_entregue==null?'—':matQty(x.qtde_entregue)),'os-meta');}if(!data.solicitacoes.length)osEl(hist,'div','Nenhuma SC vinculada.','os-meta');
 osEl(hist,'h4','Saídas avulsas no CPS');for(const x of data.saidas){const r=osEl(hist,'div',null,'os-line');osEl(r,'strong','Saída #'+x.saida+' · '+(x.descricao||x.cod_interno));osEl(r,'div',matQty(x.qtde)+' '+(x.unidade||'')+' · '+(Number(x.estoque_baixado)===1?'Baixada':'Não baixada')+' · '+matDate(x.dt_efetiva||x.data)+' · '+(x.funcionario_retirou||''),'os-meta');if(x.vl_custo_total!=null)osEl(r,'div','Custo: '+Number(x.vl_custo_total).toLocaleString('pt-BR',{style:'currency',currency:'BRL'}),'os-meta');}if(!data.saidas.length)osEl(hist,'div','Nenhuma saída vinculada.','os-meta');}catch(e){osEl(hist,'div','CPS: '+e.message,'os-meta');}};
 matReturn=refresh;await refresh();
}
async function matQueue(){
 $('matQueueRows').textContent='Carregando...';try{const rows=await request('/materiais/necessidades');const q=$('matQueueSearch').value.toLowerCase(),status=$('matQueueStatus').value;const target=$('matQueueRows');target.replaceChildren();for(const n of rows.filter(n=>(!status||n.status===status)&&[n.os_id,n.descricao,n.cod_interno,n.os_titulo,n.criado_nome].some(v=>String(v??'').toLowerCase().includes(q))))matRow(target,n,matQueue);if(!target.children.length)osEl(target,'div','Nenhuma necessidade encontrada.','os-meta');}catch(e){$('matQueueRows').textContent=e.message;}
}
function matInit(){
 $('openMaterials').onclick=()=>{$('home').hidden=true;$('matView').hidden=false;$('matQueueStatus').value=hasPerm('materiais_aprovar')?'PENDENTE':'';matQueue();};
 $('matBack').onclick=()=>{$('matView').hidden=true;$('home').hidden=false;};$('matQueueRefresh').onclick=matQueue;$('matQueueStatus').onchange=matQueue;$('matQueueSearch').onchange=matQueue;
 $('matOpenCatalog').onclick=()=>matCatalogOpen();$('matClose').onclick=()=>$('matCatalogDialog').close();$('matFree').onclick=()=>matChoose(null);$('matCancel').onclick=()=>$('matForm').hidden=true;
 $('matQuery').oninput=()=>{clearTimeout(matTimer);matTimer=setTimeout(()=>matSearch(),350);};$('matAvailable').onchange=()=>matSearch();
 for(const k of matLevels)$('matFilter_'+k).onchange=()=>{let after=false;for(const j of matLevels){if(after)$('matFilter_'+j).value='';if(j===k)after=true;}matSelectFilters();matSearch();};
 $('matClear').onclick=()=>{$('matQuery').value='';$('matAvailable').checked=false;matSelectFilters(true);matSearch();};$('matPrev').onclick=()=>{matOffset=Math.max(0,matOffset-100);matSearch(false);};$('matNext').onclick=()=>{matOffset+=100;matSearch(false);};
 $('matType').onchange=()=>{$('matDest').value='COMPRA';};
 $('matForm').onsubmit=async e=>{e.preventDefault();const o=matOs;if(!o)return;const p=matProduct;$('matSave').disabled=true;try{await request('/os/'+o.id+'/materiais',planJSON({tipo:$('matType').value,cod_produto:p?.cod_produto??null,descricao:$('matDesc').value.trim(),unidade:$('matUnit').value.trim(),quantidade:$('matQuantity').value,destino:$('matDest').value,necessidade_em:$('matNeedDate').value,observacao:$('matObs').value.trim()||null}));$('matForm').hidden=true;matMessage('Necessidade registrada. Aguardando aprovação.');if(matReturn)await matReturn();}catch(err){matError(err);}finally{$('matSave').disabled=false;}};
 $('matReviewForm').onsubmit=e=>{e.preventDefault();matReviewSave('APROVAR');};$('matReject').onclick=()=>matReviewSave('REJEITAR');$('matReviewClose').onclick=()=>$('matReviewDialog').close();
}
