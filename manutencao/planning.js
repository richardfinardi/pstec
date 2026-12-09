
let planningMode='modelos',planningModels=[],planningPlans=[],planningSectors=[],planningEquip=[],planningPeople=[],modelEdit=null,prevEdit=null,prevModelCreating=false;
const planJSON=(data,method='POST')=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
const planId=id=>Number($(id).value)||null;
const planDate=d=>d?String(d).slice(0,10).split('-').reverse().join('/'):'—';
function planMsg(t,bad=false){$('planningMsg').textContent=t;$('planningMsg').style.color=bad?'#b91c1c':'';}
function planError(e){if(e.status===401)showLogin(e.message);else planMsg(e.message,true);}
function modelMatches(m,s,e,n){return (!m.setor_id||String(m.setor_id)===String(s||''))&&(!m.equipamento_id||String(m.equipamento_id)===String(e||''))&&(!m.natureza||m.natureza===n);}
function modelLabel(m){return m.nome+' · v'+m.versao;}
function planSelect(id,rows,first,value=''){const sel=$(id);sel.replaceChildren(new Option(first,''));for(const r of rows)sel.append(new Option(r.nome+(r.ativo===false?' (inativo)':''),String(r.id)));sel.value=value??'';}
function planModelsOptions(sel,models,s,e,n,pinned=null,first='Sem modelo'){
 const old=sel.value;sel.replaceChildren(new Option(first,''));
 for(const m of models.filter(m=>(m.ativo||String(m.id)===String(pinned))&&modelMatches(m,s,e,n)))sel.append(new Option(modelLabel(m)+(m.ativo?'':' (versão anterior)'),String(m.id)));
 if([...sel.options].some(o=>o.value===String(old)))sel.value=old;
}
function planEquipment(id,sector,value=''){
 const rows=planningEquip.filter(e=>e.ativo&&(!sector||!e.setor_id||String(e.setor_id)===String(sector)));
 planSelect(id,rows,'Sem equipamento',value);
}
function planAddItem(item={}){
 const row=osEl($('modelItems'),'div',null,'model-item');
 const text=osEl(row,'input');text.placeholder='Descrição da atividade';text.required=true;text.maxLength=2000;text.value=item.descricao||'';text.setAttribute('aria-label','Descrição da atividade');
 const hours=osEl(row,'input');hours.type='number';hours.min='0';hours.max='9999999999.99';hours.step='0.01';hours.placeholder='Horas (h)';hours.title='Horas previstas da atividade';hours.setAttribute('aria-label','Horas previstas da atividade');hours.className='model-hours';hours.value=item.horas_previstas??'';hours.oninput=planModelHours;row.addEventListener('input',planModelHours);
 const label=osEl(row,'label',null,'model-required');const ck=osEl(label,'input');ck.type='checkbox';ck.checked=item.obrigatorio!==false;label.append('Obrigatória');
 const up=osEl(row,'button','↑','secondary');up.type='button';up.title='Mover para cima';up.onclick=()=>{if(row.previousElementSibling)row.parentNode.insertBefore(row,row.previousElementSibling);};
 const down=osEl(row,'button','↓','secondary');down.type='button';down.title='Mover para baixo';down.onclick=()=>{if(row.nextElementSibling)row.parentNode.insertBefore(row.nextElementSibling,row);};
 const del=osEl(row,'button','Excluir','secondary');del.type='button';del.onclick=()=>{row.remove();planModelHours();};planModelHours();
}
function planModelHours(){
 const fields=[...$('modelItems').querySelectorAll('.model-hours')],filled=fields.filter(f=>f.value!==''),total=filled.reduce((sum,f)=>sum+Number(f.value),0);
 $('modelHoursTotal').textContent='Horas previstas: '+(filled.length?osHoursLabel(total):'—')+' · '+(fields.length-filled.length)+' atividade(s) sem previsão';
}
function planModelForm(m=null,copy=false){
 modelEdit=copy?null:m?.id??null;$('modelForm').reset();$('modelFormTitle').textContent=copy?'Duplicar modelo':m?'Nova versão de '+modelLabel(m):'Novo modelo';
 $('modelName').value=m?(m.nome+(copy?' - cópia':'')):'';
 planSelect('modelSector',planningSectors.filter(s=>s.ativo),'Qualquer setor',m?.setor_id);
 planEquipment('modelEquip',$('modelSector').value,m?.equipamento_id);
 $('modelNature').value=m?.natureza||'';$('modelItems').replaceChildren();for(const i of m?.itens||[{}])planAddItem(i);planModelHours();
 $('modelForm').hidden=false;$('modelName').focus();$('modelForm').scrollIntoView({block:'nearest'});
}
function planModelFromPreventiva(){
 if(!hasPerm('modelos_ver')||!hasPerm('modelos_editar')||!hasPerm('preventivas_editar'))return;
 if(!planId('prevSector')){planMsg('Selecione o setor antes de criar o checklist.',true);$('prevSector').focus();return;}
 planMsg('');prevModelCreating=true;
 $('prevModelDialogBody').append($('modelForm'));
 planModelForm({nome:'Checklist - '+($('prevName').value.trim()||$('prevSector').selectedOptions[0].textContent),setor_id:planId('prevSector'),equipamento_id:planId('prevEquip'),natureza:'PREVENTIVA',itens:[{}]},false);
 modelEdit=null;
 $('modelFormTitle').textContent='Novo checklist da preventiva';
 for(const id of ['modelSector','modelEquip','modelNature'])$(id).disabled=true;
 $('prevModelDialogMsg').textContent='';
 $('prevModelDialog').showModal();$('modelName').focus();
}
function planModelRestore(){
 if(!prevModelCreating)return;
 prevModelCreating=false;modelEdit=null;
 $('modelForm').hidden=true;
 for(const id of ['modelSector','modelEquip','modelNature'])$(id).disabled=false;
 $('modelFormSlot').append($('modelForm'));
}
function planModelClose(){
 if($('modelSave').disabled)return;
 if($('prevModelDialog').open)$('prevModelDialog').close();
 planModelRestore();
}
function planModelRender(){
 const target=$('modelRows');target.replaceChildren();const q=$('planningSearch').value.trim().toLowerCase(),showOld=$('modelOld').checked;
 const latest=new Map();for(const m of planningModels)latest.set(m.familia_id,Math.max(latest.get(m.familia_id)||0,m.versao));
 for(const m of planningModels.filter(m=>(showOld||latest.get(m.familia_id)===m.versao)&&[m.nome,m.setor,m.equipamento,m.natureza].some(v=>String(v??'').toLowerCase().includes(q)))){
  const card=osEl(target,'article',null,'ch-card plan-card');const head=osEl(card,'div',null,'toolbar');
  osEl(head,'strong',modelLabel(m));osEl(head,'span',m.ativo?'Ativo':latest.get(m.familia_id)===m.versao?'Inativo':'Versão anterior','badge');
  osEl(card,'div',[m.setor||'Todos os setores',m.equipamento||'Qualquer equipamento',m.natureza||'Todas as naturezas'].join(' · '),'ch-meta');
  const det=osEl(card,'details');const filled=m.itens.filter(i=>i.horas_previstas!=null);osEl(det,'summary',m.itens.length+' atividades · '+(filled.length?osHoursLabel(filled.reduce((s,i)=>s+Number(i.horas_previstas),0)):'Sem previsão')+(filled.length<m.itens.length?' · '+(m.itens.length-filled.length)+' sem horas':''));const ol=osEl(det,'ol');for(const i of m.itens)osEl(ol,'li',i.descricao+(i.obrigatorio?' *':'')+' · '+osHoursLabel(i.horas_previstas));
  if(hasPerm('modelos_editar')){const a=osEl(card,'div',null,'actions');if(latest.get(m.familia_id)===m.versao){
   const b=osEl(a,'button','Nova versão','secondary');b.type='button';b.onclick=()=>planModelForm(m);
   const active=osEl(a,'button',m.ativo?'Desativar':'Ativar','secondary');active.type='button';active.onclick=async()=>{if(m.ativo&&!confirm('Desativar modelo para novas aplicações? Planos existentes manterão a versão vinculada.'))return;active.disabled=true;try{await request('/modelos/'+m.id+'/ativo',planJSON({ativo:!m.ativo},'PATCH'));await planningLoad();}catch(e){planError(e);}finally{active.disabled=false;}};
  }const dup=osEl(a,'button','Duplicar','secondary');dup.type='button';dup.onclick=()=>planModelForm(m,true);}
 }
 if(!target.children.length)osEl(target,'div','Nenhum modelo encontrado.','ch-meta');
}
function planRefreshModelOptions(pinned=null){planModelsOptions($('prevModel'),planningModels,$('prevSector').value,$('prevEquip').value,'PREVENTIVA',pinned,'Selecione o checklist');}
function planPreventivaForm(p=null){
 prevEdit=p?.id??null;$('prevForm').reset();$('prevForm').dataset.originalDate=p?.proxima_data||'';$('prevTitle').textContent=p?'Editar plano #'+p.id:'Novo plano preventivo';
 $('prevName').value=p?.nome||'';$('prevDesc').value=p?.descricao||'';planSelect('prevSector',planningSectors.filter(x=>x.ativo),'Selecione',p?.setor_id);planEquipment('prevEquip',$('prevSector').value,p?.equipamento_id);
 $('prevModel').dataset.pinned=p?.modelo_id||'';planRefreshModelOptions(p?.modelo_id);$('prevModel').value=p?.modelo_id||'';
 $('prevPriority').value=p?.prioridade||'MEDIA';$('prevInterval').value=p?.intervalo??1;$('prevUnit').value=p?.unidade||'MESES';$('prevDate').value=p?.proxima_data||new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Sao_Paulo'}).format(new Date());$('prevTime').value=p?.horario?.slice(0,5)||'08:00';$('prevDuration').value=p?.duracao_min??60;$('prevLead').value=p?.antecedencia??7;$('prevActive').checked=p?.ativo??true;
 osPeople($('prevTech'),planningPeople,(p?.tecnicos||[]).map(t=>({...t,papel:'TECNICO'})),'TECNICO',false);
 $('prevModelNew').hidden=!(hasPerm('modelos_ver')&&hasPerm('modelos_editar')&&hasPerm('preventivas_editar'));$('prevForm').hidden=false;$('prevName').focus();$('prevForm').scrollIntoView({block:'nearest'});
}
async function planHistory(p,container,button){
 if(!container.hidden){container.hidden=true;button.textContent='Histórico';return;}
 button.disabled=true;container.hidden=false;container.textContent='Carregando...';
 try{const rows=await request('/preventivas/'+p.id+'/historico');container.replaceChildren();button.textContent='Ocultar histórico';
 if(!rows.length)osEl(container,'div','Nenhuma OS gerada.','ch-meta');
 for(const r of rows){const line=osEl(container,'div',null,'plan-hist-row');const desc=osEl(line,'div');osEl(desc,'strong','OS #'+r.os_id+' · '+planDate(r.data_prevista));osEl(desc,'div',(osStatusLabels[r.status]||r.status)+' · '+r.modelo+' v'+r.versao,'ch-meta');if(r.fim_real)osEl(desc,'div','Executada em '+osDate(r.fim_real),'ch-meta');if(hasPerm('os_ver')){const b=osEl(line,'button','Abrir OS','secondary');b.type='button';b.onclick=()=>osOpen(r.os_id);}}
 }catch(e){container.textContent=e.message;}finally{button.disabled=false;}
}
function planPreventivaRender(){
 const target=$('prevRows');target.replaceChildren();const q=$('planningSearch').value.trim().toLowerCase();const rows=planningPlans.filter(p=>[p.nome,p.setor,p.equipamento,p.modelo].some(v=>String(v??'').toLowerCase().includes(q)));
 const totals=rows.reduce((a,p)=>({total:a.total+Number(p.total),done:a.done+Number(p.finalizadas),late:a.late+Number(p.vencidas),on:a.on+Number(p.no_prazo),cancel:a.cancel+Number(p.canceladas),due:a.due+Number(p.devidas),met:a.met+Number(p.cumpridas)}),{total:0,done:0,late:0,on:0,cancel:0,due:0,met:0});
 $('prevSummary').textContent='OS geradas: '+totals.total+' · Finalizadas: '+totals.done+' · Vencidas: '+totals.late+' · Canceladas: '+totals.cancel+' · Cumprimento no prazo (das já devidas): '+(totals.due?Math.round(100*totals.met/totals.due)+'%':'—');
 for(const p of rows){
  const card=osEl(target,'article',null,'ch-card plan-card');const head=osEl(card,'div',null,'toolbar');osEl(head,'strong','#'+p.id+' · '+p.nome);osEl(head,'span',p.ativo?'Ativo':'Pausado','badge');
  osEl(card,'div',[p.setor,p.equipamento].filter(Boolean).join(' · '),'ch-meta');osEl(card,'div','A cada '+p.intervalo+' '+p.unidade.toLowerCase()+' · '+p.duracao_min+' min · Antecedência '+p.antecedencia+' dias','ch-meta');
  osEl(card,'div','Próxima OS a gerar: '+planDate(p.proxima_data)+' às '+p.horario.slice(0,5),'plan-next');osEl(card,'div','Checklist: '+p.modelo+' v'+p.modelo_versao+(p.modelo_ativo?'':' (versão anterior/inativa)'),'ch-meta');
  osEl(card,'div','Técnicos: '+(p.tecnicos.map(t=>t.nome).join(', ')||'Não atribuídos'),'ch-meta');
  osEl(card,'div','Geradas: '+p.total+' · Finalizadas: '+p.finalizadas+' · Vencidas: '+p.vencidas+' · Canceladas: '+p.canceladas,'ch-meta');
  if(p.ultimo_erro)osEl(card,'div',p.ultimo_erro,'ch-alert');
  const a=osEl(card,'div',null,'actions');if(hasPerm('preventivas_editar')){const b=osEl(a,'button','Editar plano','secondary');b.type='button';b.onclick=()=>planPreventivaForm(p);}
  const h=osEl(a,'button','Histórico','secondary');h.type='button';const panel=osEl(card,'div',null,'ch-history');panel.hidden=true;h.onclick=()=>planHistory(p,panel,h);
 }
 if(!rows.length)osEl(target,'div','Nenhum plano encontrado.','ch-meta');
}
function planningRender(){if(planningMode==='modelos')planModelRender();else planPreventivaRender();}
async function planningLoad(){
 planMsg('Carregando...');
 try{
  if(planningMode==='modelos'){planningModels=await request('/modelos');if(hasPerm('modelos_editar'))[planningSectors,planningEquip]=await Promise.all([request('/setores'),request('/equipamentos')]);}
  else{planningPlans=await request('/preventivas');if(hasPerm('preventivas_editar'))[planningModels,planningSectors,planningEquip,planningPeople]=await Promise.all([request('/modelos'),request('/setores'),request('/equipamentos'),request('/preventivas/tecnicos')]);}
  planningRender();planMsg('');
 }catch(e){planError(e);}
}
function planningEnter(mode){
 planningMode=mode;$('home').hidden=true;$('planningView').hidden=false;$('planningTitle').textContent=mode==='modelos'?'Modelos de checklist':'Manutenção preventiva';$('modelPanel').hidden=mode!=='modelos';$('prevPanel').hidden=mode!=='preventivas';
 $('modelForm').hidden=true;$('prevForm').hidden=true;$('planningSearch').value='';$('modelNew').hidden=!hasPerm('modelos_editar');$('prevNew').hidden=!hasPerm('preventivas_editar');$('prevGenerate').hidden=!hasPerm('preventivas_gerar');planningLoad();
}
function osModelRefresh(models){
 planModelsOptions($('osModel'),models,$('osSector').value,$('osEquip').value,$('osNature').value);
}
async function osModelSetup(o){
 $('osModelWrap').hidden=!!o||!hasPerm('modelos_aplicar')||!hasPerm('os_checklist_criar');$('osModel').replaceChildren(new Option('Sem modelo',''));
 if($('osModelWrap').hidden)return;
 try{const models=await request('/modelos');const refresh=()=>osModelRefresh(models);$('osSector').onchange=refresh;$('osNature').onchange=refresh;const prev=$('osEquip').onchange;$('osEquip').onchange=e=>{if(prev)prev(e);refresh();};refresh();}
 catch(e){$('osModel').replaceChildren(new Option('Modelos indisponíveis',''));}
}
function osModelApply(box,o){
 if(!hasPerm('modelos_aplicar')||!hasPerm('os_checklist_criar')||osClosed(o)||o.status==='AGUARDANDO_VALIDACAO')return;
 const row=osEl(box,'div',null,'plan-apply');const sel=osEl(row,'select');sel.append(new Option('Selecione um modelo',''));const b=osEl(row,'button','Aplicar modelo','secondary');b.type='button';b.disabled=true;
 sel.onchange=()=>{b.disabled=!sel.value;};
 request('/modelos').then(models=>{planModelsOptions(sel,models,o.setor_id,o.equipamento_id,o.natureza,null,'Selecione um modelo');}).catch(e=>{sel.replaceChildren(new Option('Modelos indisponíveis',''));});
 b.onclick=async()=>{if(!sel.value)return;b.disabled=true;try{await request('/os/'+o.id+'/modelo',planJSON({modelo_id:Number(sel.value)}));if(!$('osView').hidden)await osLoad();await osOpen(o.id);}catch(e){osError(e,true);}finally{b.disabled=!sel.value;}};
}
function planningInit(){
 $('openModels').onclick=()=>planningEnter('modelos');$('openPreventivas').onclick=()=>planningEnter('preventivas');$('planningBack').onclick=()=>{$('planningView').hidden=true;$('home').hidden=false;};$('planningReload').onclick=planningLoad;$('planningSearch').oninput=planningRender;$('modelOld').onchange=planModelRender;
 $('modelNew').onclick=()=>planModelForm();$('modelCancel').onclick=()=>{if(prevModelCreating)planModelClose();else $('modelForm').hidden=true;};$('prevModelNew').onclick=planModelFromPreventiva;$('prevModelDialogClose').onclick=planModelClose;$('prevModelDialog').addEventListener('cancel',e=>{e.preventDefault();planModelClose();});$('prevModelDialog').addEventListener('close',planModelRestore);$('modelAddItem').onclick=()=>planAddItem();$('modelSector').onchange=()=>planEquipment('modelEquip',$('modelSector').value,$('modelEquip').value);
 $('modelEquip').onchange=()=>{const e=planningEquip.find(e=>String(e.id)===$('modelEquip').value);if(e?.setor_id&&[...$('modelSector').options].some(o=>o.value===String(e.setor_id)))$('modelSector').value=e.setor_id;};
 $('modelForm').onsubmit=async e=>{
  e.preventDefault();if($('modelSave').disabled)return;
  const contextual=prevModelCreating,editing=modelEdit;$('modelSave').disabled=true;$('modelCancel').disabled=true;$('prevModelDialogClose').disabled=true;
  if(contextual)$('prevModelDialogMsg').textContent='';
  try{
   const itens=[...$('modelItems').children].map(row=>({descricao:row.querySelector('input[type=text],input:not([type])').value.trim(),obrigatorio:row.querySelector('input[type=checkbox]').checked,horas_previstas:row.querySelector('.model-hours').value||null}));
   if(!itens.length||itens.some(i=>!i.descricao))throw Error('Informe pelo menos uma atividade válida.');
   const data={nome:$('modelName').value.trim(),setor_id:planId('modelSector'),equipamento_id:planId('modelEquip'),natureza:$('modelNature').value||null,itens};
   const saved=await request('/modelos'+(editing?'/'+editing:''),planJSON(data,editing?'PUT':'POST'));
   if(contextual){
    const created={...data,id:saved.id,versao:saved.versao,ativo:true,familia_id:saved.id};
    planningModels=planningModels.filter(m=>String(m.id)!==String(saved.id));planningModels.push(created);
    planRefreshModelOptions($('prevModel').dataset.pinned);$('prevModel').value=String(saved.id);
    if($('prevModelDialog').open)$('prevModelDialog').close();planModelRestore();
    planMsg('Checklist criado e vinculado ao formulário. Salve o plano para concluir.');$('prevModel').focus();
   }else{$('modelForm').hidden=true;await planningLoad();planMsg('Modelo salvo.');}
  }catch(err){
   if(err.status===401)showLogin(err.message);
   else if(contextual)$('prevModelDialogMsg').textContent=err.message;
   else planError(err);
  }finally{$('modelSave').disabled=false;$('modelCancel').disabled=false;$('prevModelDialogClose').disabled=false;}
 };
 $('prevNew').onclick=()=>planPreventivaForm();$('prevCancel').onclick=()=>{$('prevForm').hidden=true;};
 $('prevSector').onchange=()=>{planEquipment('prevEquip',$('prevSector').value,$('prevEquip').value);planRefreshModelOptions($('prevModel').dataset.pinned);};
 $('prevEquip').onchange=()=>{const e=planningEquip.find(x=>String(x.id)===$('prevEquip').value);if(e?.setor_id&&[...$('prevSector').options].some(x=>x.value===String(e.setor_id)))$('prevSector').value=e.setor_id;planRefreshModelOptions($('prevModel').dataset.pinned);};
 $('prevForm').onsubmit=async e=>{e.preventDefault();$('prevSave').disabled=true;try{
 const data={proxima_original:$('prevForm').dataset.originalDate||null,nome:$('prevName').value.trim(),descricao:$('prevDesc').value.trim(),setor_id:planId('prevSector'),equipamento_id:planId('prevEquip'),modelo_id:planId('prevModel'),prioridade:$('prevPriority').value,intervalo:Number($('prevInterval').value),unidade:$('prevUnit').value,proxima_data:$('prevDate').value,horario:$('prevTime').value,duracao_min:Number($('prevDuration').value),antecedencia:Number($('prevLead').value),tecnicos:osSelected('prevTech'),ativo:$('prevActive').checked};
 await request('/preventivas'+(prevEdit?'/'+prevEdit:''),planJSON(data,prevEdit?'PUT':'POST'));$('prevForm').hidden=true;await planningLoad();planMsg('Plano salvo.');}catch(err){planError(err);}finally{$('prevSave').disabled=false;}};
 $('prevGenerate').onclick=async()=>{$('prevGenerate').disabled=true;try{const r=await request('/preventivas/gerar',{method:'POST'});await planningLoad();planMsg(r.geradas.length+' OS gerada(s) · '+r.erros.length+' erro(s).',r.erros.length>0);}catch(e){planError(e);}finally{$('prevGenerate').disabled=false;}};
}
