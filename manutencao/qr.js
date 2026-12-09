
const QR_BASE='https://consultoriarf.net/pstec/manutencao/';
let qrStream=null,qrRun=0,qrTarget='',qrEntryData=null;
function qrRef(kind,id){return kind+':'+id;}
function qrURL(kind,id){const u=new URL(QR_BASE);u.searchParams.set('qr',qrRef(kind,id));return u.href;}
function qrParse(raw){
 let code=String(raw||'').trim();
 if(!/^[es]:[1-9][0-9]*$/.test(code)){
  let u;try{u=new URL(code);}catch{throw Error('QR Code inválido.');}
  const base=new URL(QR_BASE);
  if(u.origin!==base.origin||![base.pathname,base.pathname+'index.html',base.pathname.slice(0,-1)].includes(u.pathname))throw Error('QR Code não pertence ao PCM PSTEC.');
  code=u.searchParams.get('qr')||'';
 }
 const m=/^([es]):([1-9][0-9]{0,15})$/.exec(code);
 if(!m||!Number.isSafeInteger(Number(m[2])))throw Error('Código inválido.');
 return {kind:m[1],id:Number(m[2])};
}
async function qrResolve(ref){
 const [sectors,equip]=await Promise.all([request('/setores'),request('/equipamentos')]);
 const record=(ref.kind==='e'?equip:sectors).find(x=>String(x.id)===String(ref.id)&&x.ativo);
 if(!record)throw Error('Equipamento ou setor inexistente ou inativo.');
 return {...ref,record,setor:ref.kind==='s'?record:sectors.find(x=>x.ativo&&String(x.id)===String(record.setor_id))};
}
function qrApply(q,target){
 const ch=target==='ch',sector=$(ch?'chSector':'osSector'),equip=$(ch?'chEquip':'osEquip'),local=$(ch?'chLocal':'osLocal'),sid=q.setor?String(q.setor.id):'';
 if(sid&&![...sector.options].some(x=>x.value===sid))throw Error('Setor indisponível. Reabra o formulário.');
 if(q.kind==='e'&&![...equip.options].some(x=>x.value===String(q.id)))throw Error('Equipamento indisponível. Reabra o formulário.');
 sector.value=sid;equip.value=q.kind==='e'?String(q.id):'';local.value=q.kind==='s'?q.record.nome:'';
 if(!ch&&!$('osTitleInput').value.trim())$('osTitleInput').value=q.record.nome;
 (ch?chFeedback:osDMsg)(q.kind==='e'&&!sid?'Máquina identificada. Selecione o setor.':'QR Code: '+q.record.nome);
 if(!sid)sector.focus();else $(ch?'chDesc':'osDesc').focus();
}
function qrLabel({kind,record:r}){
 const el=document.createElement('article');el.className='qr-label';
 osEl(el,'b','PSTEC | PCM');osEl(el,'div',kind==='e'?'EQUIPAMENTO':'SETOR','qr-info');osEl(el,'div',r.nome,'qr-name');
 if(kind==='e'){const info=[r.tag?'TAG '+r.tag:'',r.setor].filter(Boolean).join(' · ');if(info)osEl(el,'div',info,'qr-info');}
 const tmp=document.createElement('div');const qr=new QRCode(tmp,{text:qrURL(kind,r.id),width:256,height:256,correctLevel:QRCode.CorrectLevel.M,colorDark:'#000',colorLight:'#fff'});
 const matrix=qr._oQRCode;if(!matrix)throw Error('Gerador QR indisponível neste navegador.');
 const count=matrix.getModuleCount(),quiet=4,unit=16,side=(count+2*quiet)*unit;
 const cv=document.createElement('canvas');cv.width=cv.height=side;const cx=cv.getContext('2d');
 cx.fillStyle='#fff';cx.fillRect(0,0,side,side);cx.fillStyle='#000';
 for(let row=0;row<count;row++)for(let col=0;col<count;col++)if(matrix.isDark(row,col))cx.fillRect((col+quiet)*unit,(row+quiet)*unit,unit,unit);
 const img=document.createElement('img');img.alt='QR '+qrRef(kind,r.id);img.src=cv.toDataURL('image/png');el.append(img);osEl(el,'div',qrRef(kind,r.id).toUpperCase(),'qr-info');return el;
}
async function qrPreview(items){
 if(!hasPerm('equip_ver')||!hasPerm('qr_imprimir'))return;
 if(!items.length){equipFeedback('Nenhum cadastro ativo.',true);return;}
 const grid=$('qrPreviewGrid');grid.replaceChildren();grid.classList.toggle('qr-single',items.length===1);$('qrPrintCount').textContent=items.length+' etiqueta(s)';$('qrPrintNow').disabled=true;$('qrPrintDialog').showModal();
 try{if(typeof QRCode==='undefined')throw Error('Gerador QR indisponível. Atualize a página.');for(const item of items)grid.append(qrLabel(item));await Promise.all([...grid.querySelectorAll('img')].map(i=>i.decode()));$('qrPrintNow').disabled=false;}
 catch(e){$('qrPrintCount').textContent=e.message;}
}
function qrStop(){qrRun++;if(qrStream){qrStream.getTracks().forEach(t=>t.stop());qrStream=null;}const v=$('qrVideo');v.srcObject=null;v.hidden=true;$('qrCamera').disabled=false;}
function qrMsg(t,bad=false){$('qrScanMsg').textContent=t;$('qrScanMsg').style.color=bad?'#b91c1c':'';}
function qrOpenScan(target){qrStop();qrTarget=target;$('qrManual').value='';$('qrPhoto').value='';qrMsg('');$('qrScanDialog').showModal();qrCameraStart();}
async function qrUse(raw){
 qrStop();const run=qrRun;qrMsg('Identificando...');
 try{const q=await qrResolve(qrParse(raw));if(run!==qrRun||!$('qrScanDialog').open)return;qrApply(q,qrTarget);$('qrScanDialog').close();}
 catch(e){if(run===qrRun){if(e.status===401)showLogin(e.message);else qrMsg(e.message,true);}}
}
function qrDecode(src,canvas){
 if(typeof jsQR!=='function')throw Error('Leitor QR indisponível.');
 const w=src.videoWidth||src.naturalWidth,h=src.videoHeight||src.naturalHeight;if(!w||!h)return null;
 const scale=Math.min(1,1200/Math.max(w,h));canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale));
 const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(src,0,0,canvas.width,canvas.height);const d=ctx.getImageData(0,0,canvas.width,canvas.height);
 return jsQR(d.data,d.width,d.height,{inversionAttempts:'attemptBoth'})?.data||null;
}
async function qrCameraStart(){
 qrStop();const run=qrRun,v=$('qrVideo');$('qrCamera').disabled=true;
 try{
  if(!navigator.mediaDevices?.getUserMedia||typeof jsQR!=='function')throw Error();
  const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
  if(run!==qrRun||!$('qrScanDialog').open){stream.getTracks().forEach(t=>t.stop());return;}
  qrStream=stream;v.srcObject=stream;v.hidden=false;await v.play();qrMsg('Posicione o QR Code na câmera.');
  const canvas=document.createElement('canvas');let last=0;
  function tick(ts){if(run!==qrRun)return;if(ts-last>=180&&v.readyState>=2){last=ts;try{const code=qrDecode(v,canvas);if(code){qrUse(code);return;}}catch(e){qrStop();qrMsg(e.message,true);return;}}requestAnimationFrame(tick);}
  requestAnimationFrame(tick);
 }catch(e){if(run===qrRun){qrStop();qrMsg('Câmera indisponível. Use uma foto ou cole o link.',true);}}
}
function qrClearURL(){const u=new URL(location.href);u.searchParams.delete('qr');history.replaceState(null,'',u.href);}
async function qrEntry(){
 const param=new URL(location.href).searchParams.get('qr');if(!param)return;
 const dialog=$('qrEntryDialog');qrEntryData=null;$('qrEntryTitle').textContent='QR Code';$('qrEntryInfo').textContent='';$('qrEntryCh').hidden=true;$('qrEntryOS').hidden=true;
 try{
  const canCh=hasPerm('chamados_ver')&&hasPerm('chamados_criar'),canOS=hasPerm('os_ver')&&hasPerm('os_criar')&&currentUser?.perfil!=='SOLICITANTE';
  if(!canCh&&!canOS)throw Error('Seu perfil não permite abrir chamado ou OS.');
  const q=await qrResolve(qrParse(param));if(!token)return;qrEntryData=q;$('qrEntryTitle').textContent=q.record.nome;$('qrEntryInfo').textContent=q.kind==='s'?'Setor':q.setor?'Equipamento · '+q.setor.nome:'Equipamento sem setor vinculado';
  $('qrEntryCh').hidden=!canCh;$('qrEntryOS').hidden=!canOS;
 }catch(e){if(e.status===401){showLogin(e.message);return;}$('qrEntryInfo').textContent=e.message;}
 if(token&&!dialog.open)dialog.showModal();
}
function qrInit(){
 $('qrEquipBulk').onclick=()=>qrPreview(equipRows.filter(r=>r.ativo).map(record=>({kind:'e',record})));
 $('qrSectorBulk').onclick=()=>qrPreview(sectorRows.filter(r=>r.ativo).map(record=>({kind:'s',record})));
 $('qrAll').onclick=()=>qrPreview([...equipRows.filter(r=>r.ativo).map(record=>({kind:'e',record})),...sectorRows.filter(r=>r.ativo).map(record=>({kind:'s',record}))]);
 $('qrPrintClose').onclick=()=>$('qrPrintDialog').close();
 $('qrPrintNow').onclick=async()=>{const root=$('qrPrintRoot');root.replaceChildren(...[...$('qrPreviewGrid').children].map(el=>el.cloneNode(true)));await Promise.all([...root.querySelectorAll('img')].map(i=>i.decode()));$('qrPrintDialog').close();document.body.classList.add('qr-printing');window.print();};
 window.addEventListener('afterprint',()=>{document.body.classList.remove('qr-printing');$('qrPrintRoot').replaceChildren();});
 $('qrChScan').onclick=()=>qrOpenScan('ch');$('qrOsScan').onclick=()=>qrOpenScan('os');
 $('qrScanClose').onclick=()=>$('qrScanDialog').close();$('qrScanDialog').addEventListener('close',qrStop);$('qrCamera').onclick=qrCameraStart;
 $('qrManualApply').onclick=()=>qrUse($('qrManual').value);$('qrManual').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();qrUse($('qrManual').value);}};
 $('qrPhoto').onchange=async e=>{const file=e.target.files?.[0];if(!file)return;qrStop();const run=qrRun,url=URL.createObjectURL(file);try{const img=new Image();img.src=url;await img.decode();if(run!==qrRun)return;const code=qrDecode(img,document.createElement('canvas'));if(!code)throw Error('QR Code não localizado na foto.');await qrUse(code);}catch(err){if(run===qrRun)qrMsg(err.message,true);}finally{URL.revokeObjectURL(url);e.target.value='';}};
 $('qrEntryClose').onclick=()=>{qrClearURL();$('qrEntryDialog').close();};$('qrEntryDialog').addEventListener('cancel',qrClearURL);
 $('qrEntryCh').onclick=async()=>{const q=qrEntryData;if(!q||!hasPerm('chamados_criar'))return;$('qrEntryDialog').close();$('openChamados').click();if(await chNew(q))qrClearURL();};
 $('qrEntryOS').onclick=async()=>{const q=qrEntryData;if(!q||!hasPerm('os_criar'))return;$('qrEntryDialog').close();osEnter('kanban');if(await osEditForm(null,null,q))qrClearURL();};
}
