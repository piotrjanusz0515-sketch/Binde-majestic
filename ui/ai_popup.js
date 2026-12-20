let curUid = '', curImg = '';
function esc(s){return String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function setImgData(dataUrl){
  curImg = dataUrl || '';
  const st = document.getElementById('img-strip');
  const pr = document.getElementById('img-prev');
  if(curImg){ pr.src = curImg; st.classList.add('show'); }
  else { pr.src = ''; st.classList.remove('show'); }
}
function clearImg(){ setImgData(''); document.getElementById('fimg').value = ''; }
function pickFile(el){
  const f = el.files && el.files[0]; if(!f) return;
  const r = new FileReader();
  r.onload = () => setImgData(r.result);
  r.readAsDataURL(f);
}
document.addEventListener('paste', e => {
  const items = (e.clipboardData && e.clipboardData.items) || [];
  for(const it of items){
    if(it.type && it.type.startsWith('image/')){
      const f = it.getAsFile();
      if(f){
        const r = new FileReader();
        r.onload = () => setImgData(r.result);
        r.readAsDataURL(f);
        e.preventDefault();
        break;
      }
    }
  }
});
function insertUid(){
  if(!curUid) return;
  const inp = document.getElementById('q');
  inp.value = (inp.value + ' (UID: ' + curUid + ')').trim();
  inp.focus();
}
async function sendQ(){
  const inp = document.getElementById('q');
  const btn = document.getElementById('btn');
  const ans = document.getElementById('ans');
  const cmds = document.getElementById('cmds');
  const text = inp.value.trim();
  if((!text && !curImg) || btn.disabled) return;
  const imgToSend = curImg;
  btn.disabled = true;
  btn.textContent = '…';
  ans.classList.remove('empty');
  ans.textContent = 'Analizuję Bazę Wiedzy…';
  cmds.innerHTML = '';
  try{
    const res = await pywebview.api.ai_ask(text, imgToSend);
    if(!res.ok){
      ans.innerHTML = '<span style="color:var(--bad)">' + esc(res.error) + '</span>';
    } else {
      ans.textContent = res.text;
      clearImg();
      if(res.commands && res.commands.length){
        cmds.innerHTML = res.commands.map(c => `
          <div class="cmd-chip">
            <code>${esc(c)}</code>
            <button onclick="copyCmd(this, ${JSON.stringify(c)})">Kopiuj</button>
            <button style="background:var(--good);color:#04231a" onclick="pasteCmd(${JSON.stringify(c)})">Wklej do gry</button>
          </div>
        `).join('');
      }
    }
  } finally {
    btn.disabled = false;
    btn.textContent = 'Zapytaj';
  }
}
async function copyCmd(btn, cmd){
  await pywebview.api.uid_copy(cmd);
  const old = btn.textContent;
  btn.textContent = '✓';
  setTimeout(() => btn.textContent = old, 1000);
}
async function pasteCmd(cmd){
  await pywebview.api.ai_paste_game(cmd);
}
addEventListener('pywebviewready', async () => {
  const cfg = await pywebview.api.ai_popup_init();
  if(cfg.acc) document.documentElement.style.setProperty('--acc', cfg.acc);
  if(cfg.bg) document.documentElement.style.setProperty('--bg', cfg.bg);
  if(cfg.uid){
    curUid = cfg.uid;
    document.getElementById('uid-val').textContent = cfg.uid + (cfg.nick ? ' (' + cfg.nick + ')' : '');
    document.getElementById('uid-bar').classList.add('show');
  }
  setTimeout(() => document.getElementById('q').focus(), 80);
});
