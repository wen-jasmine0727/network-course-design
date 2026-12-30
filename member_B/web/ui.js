const $ = id => document.getElementById(id);
const icons={
 mail:'M2 5h20v14H2zM2 5l10 8 10-8',
 nodes:'M4 7h6v6H4zM16 3h5v5h-5zM16 16h5v5h-5zM10 10h3V5h3M13 10v9h3',
 routes:'M3 4h18v16H3zM3 9h18M9 9v11M3 14.5h18',
 log:'M5 3h14v18H5zM9 8h6M9 12h6M9 16h4',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 0 1 6 0c0 3-3 2-3 5M12 17v.2',
 expand:'M8 3H3v5M16 3h5v5M3 16v5h5M16 21h5v-5',
 layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 down:'M6 9l6 6 6-6',target:'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 1v6M1 12h6M12 23v-6M23 12h-6',
 orbit:'M6 17C-6 12 8 5 19 9M16 5l4 4-5 2M9 18c10 1 17-4 11-7M11 3v3m0 15v-1',
 replay:'M3 4v6h6M3 10a9 9 0 1 1 2 8', next:'M5 5v14l10-7zM19 5v14',play:'M6 4v16l13-8z',pause:'M6 5h4v14H6zM15 5h4v14h-4z', arrow:'M4 12h16m-5-5 5 5-5 5'
};
function icon(k){return '<svg viewBox="0 0 24 24" fill="'+(['play','pause'].includes(k)?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[k]+'"/></svg>'}
document.querySelectorAll('[data-icon]').forEach(i=>i.innerHTML=icon(i.dataset.icon));

let run, ports, step = 0, frac = .48, router = 'B', panel = 'packet', speed = 1;
let mode = 'lab', round = 0, playing = false, binary = false, selected = '';
let pending = false, timer, noticeTimer, epoch = 0;
const latest = () => run.events.length - 1;
const current = () => run.events[step];
const lastRound = () => run.rounds.length - 1;
const eventNames = {send:'封装', link:'链路传输', arrive:'到达', forward:'转发', receive:'解封装', drop:'丢弃'};
const esc = value => String(value).replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);

function notify(text) {
  clearTimeout(noticeTimer);
  $('notice').textContent = text;
  $('notice').hidden = false;
  noticeTimer = setTimeout(() => $('notice').hidden = true, 4200);
}

// 页面仅保留游标。前进到历史末尾时，才向 Python 请求执行下一个步骤。
async function request(action, options = {}) {
  if (pending) return false;
  pending = true;
  try {
    const response = await fetch('/api', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({session:run?.session, action, ...options})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || '请求失败');
    run = data;
    if (data.interfaces) ports = data.interfaces;
    round = lastRound();
    return true;
  } catch (error) {
    stop();
    notify(error instanceof TypeError ? '无法连接本机服务，请检查启动窗口是否仍在运行。' : error.message);
    return false;
  } finally {
    pending = false;
  }
}

$('router').innerHTML = ['A','B','C','D','E'].map(k => '<option value="'+k+'">路由器 '+k+'</option>').join('');
$('router').onchange = () => chooseRouter($('router').value);

function chooseRouter(k) {
  router = k;
  draw();
  routeTable();
}

function routeTable() {
  $('router').value = router;
  const stable = round === lastRound() && run.stable;
  $('stable').textContent = stable ? 'RIP 已收敛' : 'RIP 学习中';
  $('stable').style.color = stable ? 'var(--green)' : 'var(--gold)';
  const rows = run.rounds[round][router];
  const target = ports.find(p => p[0] === run.target)[4];
  $('rows').innerHTML = rows.map(([net,next,port,cost,changed]) => {
    const focus = mode === 'rip' ? changed : net === target;
    return '<tr class="'+(cost===16?'off':focus?'focus':'')+'"><td>'+net+'</td><td class="'+
      (next==='直连'?'direct':'')+'">'+next+'</td><td>'+port+'</td><td>'+cost+'</td></tr>';
  }).join('');
  $('roundstat').textContent = '第 '+round+' 轮　'+rows.filter(r=>r[3]<16).length+' 条可达路由';
  $('rerun').innerHTML = '<i>'+icon('replay')+'</i>重新学习';
}

const phases = ['应用层','运输层','网络层','链路层','物理层','逐跳转发','物理层','链路层','网络层','运输层','应用层'];
function timeline() {
  const rip = mode === 'rip';
  const labels = rip ? run.rounds.map((_,i)=>i===0?'初始':i===lastRound()&&run.stable?'收敛':'第 '+i+' 轮') : phases;
  const index = rip ? round : current().stage;
  const ended = run.events.at(-1).terminal;
  $('progress').classList.toggle('rip',rip);
  $('progress').innerHTML = labels.map((title,i) =>
    '<button data-step="'+i+'" class="'+(i===index?'now':i<index?'past':'')+'" '+
    (!rip && ended && i>run.events.at(-1).stage?'disabled':'')+'><b></b>'+title+'</button>').join('');
  const active = $('progress').querySelector('.now');
  if (active && $('progress').scrollWidth > $('progress').clientWidth)
    $('progress').scrollLeft = active.offsetLeft - $('progress').offsetLeft - $('progress').clientWidth/2;
  $('count').textContent = String(1+(rip?round:step)).padStart(2,'0');
  $('total').textContent = rip ? '轮' : ended ? '/ '+run.events.length : '步';
}

function tableHtml(head, rows, active=-1) {
  if (!rows.length) return '<div class="empty">当前步骤暂无记录</div>';
  return '<table><thead><tr>'+head.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+
    rows.map((row,i)=>'<tr class="'+(i===active?'focus':'')+'">'+row.map((v,j)=>
      '<td class="'+(typeof v==='string'&&v.length>22?'line':'')+'">'+esc(v)+'</td>').join('')+'</tr>').join('')+
    '</tbody></table>';
}

const parts = {
  mac:['以太网首部','#58e6fb',16], ip:['IPv4','#779eff',20], tcp:['TCP','#bb9afb',20],
  app:['应用数据','#52e1b0',16], pad:['填充','#a5aec9',8], fcs:['FCS','#ffbc68',7]
};

function packetData(e) {
  const raw = e.frame.toUpperCase().match(/../g);
  const join = (a,b,sep='') => raw.slice(a,b).join(sep);
  const num = (a,b=a+1) => parseInt(join(a,b),16);
  const ip = a => raw.slice(a,a+4).map(s=>parseInt(s,16)).join('.');
  const [ipLength,tcpLength,dataLength] = run.sizes;
  const tcp = 14+ipLength, app = tcp+tcpLength, pad = app+dataLength, crc = raw.length-4;
  const fields = {
    mac:[['源 MAC',join(6,12,':')],['目的 MAC',join(0,6,':')],['类型','0x'+join(12,14)]],
    ip:[['源 IP',ip(26)],['目的 IP',ip(30)],['TTL',num(22)],['首部校验和','0x'+join(24,26)]],
    tcp:[['源端口',num(tcp,tcp+2)],['目的端口',num(tcp+2,tcp+4)],['序号',num(tcp+4,tcp+8)],['校验和','0x'+join(tcp+16,tcp+18)]],
    app:[['消息',run.options.message],['编码','UTF-8'],['长度',dataLength+' B']],
    pad:[['填充长度',(crc-pad)+' B'],['用途','补足最小帧长']],
    fcs:[['帧检验序列',join(crc,raw.length,' ')],['覆盖范围','0 – '+(crc-1)+' B'],['算法','CRC-32']]
  };
  const spans = {mac:[0,14],ip:[14,tcp],tcp:[tcp,app],app:[app,pad],pad:[pad,crc],fcs:[crc,raw.length]};
  const focus = ({application:'app',network:'ip',transport:'tcp'})[e.layer]||'mac';
  const begin = spans[focus][0], end = begin ? pad : raw.length;
  const visible = Object.keys(spans).filter(k=>spans[k][0]>=begin && spans[k][1]<=end && spans[k][0]<spans[k][1]);
  if (!visible.includes(selected)) selected = focus;
  return {bytes:raw.slice(begin,end),fields,visible,spans,begin};
}

function dumpHex(data) {
  const {bytes,spans,begin} = data;
  const [a,b] = spans[selected], width = binary ? 5 : 16;
  let result = '';
  for(let i=0;i<bytes.length;i+=width){
    const slice=bytes.slice(i,i+width);
    result+='<em>'+i.toString(16).toUpperCase().padStart(4,'0')+'</em>'+slice.map((oct,j)=>{
      const char=binary?parseInt(oct,16).toString(2).padStart(8,'0'):oct;
      return (i+j+begin>=a && i+j+begin<b)?'<mark style="color:'+parts[selected][1]+'">'+char+'</mark>':char;
    }).join(' ');
    if(!binary) result+='   '.repeat(width-slice.length)+'<span class="ascii">'+
      slice.map(o=>{const c=parseInt(o,16);return c>=32&&c<127?esc(String.fromCharCode(c)):'·'}).join('')+'</span>';
    result+='\n';
  }
  return result;
}

function packetView(e) {
  const data = packetData(e);
  const {visible,spans,fields,bytes} = data;
  const unit = ({application:'应用数据',transport:'TCP 报文段',network:'IPv4 数据报',physical:'物理层比特流'})[e.layer] || '以太网帧';
  const tag = e.node+(e.peer?' → '+e.peer:' · '+eventNames[e.kind]);
  const size = e.layer==='physical'?bytes.length*8+' bit':bytes.length+' B';
  const ttl = visible.includes('ip')?'　TTL '+e.ttl:'';
  const blocks = visible.map(k=>{
    const [name,color,n]=parts[k],length=spans[k][1]-spans[k][0];
    return '<button data-seg="'+k+'" class="'+(k===selected?'sel':'')+'" style="--n:'+n+';color:'+color+
      '" title="'+length+' 字节">'+name+'</button>';
  }).join('');
  return '<div class="left"><div class="row"><strong>'+unit+'　<small>'+tag+'</small></strong>'+
    '<button class="more" id="more">字段详情</button><small>'+size+ttl+'</small></div>'+
    '<div class="seg">'+blocks+'</div><div class="fields">'+fields[selected].map(([k,v])=>
      '<span>'+esc(k)+'<b title="'+esc(v)+'">'+esc(v)+'</b></span>').join('')+'</div></div>'+
    '<div class="right"><div class="row"><strong>原始字节</strong><div class="switch"><button class="'+
    (!binary?'on':'')+'" data-fmt="hex">HEX</button><button data-fmt="bin" class="'+
    (binary?'on':'')+'">BIN</button></div></div><pre class="dump">'+dumpHex(data)+'</pre></div>';
}

function inspect() {
  const e = current(), rip = mode==='rip';
  const history = step !== latest();
  const end = e.kind==='drop'?'丢弃 · '+e.text:e.terminal?'已送达 '+run.target+' · TTL '+e.ttl:e.text;
  const status = rip ? '第 '+round+' 轮路由更新' : mode==='logs' ? '事件日志' : (history?'回看 · ':'')+end;
  $('state').textContent=status;
  $('state').title=status;
  $('state').className=!rip&&e.terminal?(e.kind==='drop'?'fail':'delivered'):'';
  $('route').innerHTML=(history?e.path:run.path).map(k=>
    '<span class="'+(k===e.node?'here':'')+'">'+k+'</span>').join('<i>'+icon('arrow')+'</i>');
  let body;
  if(mode==='logs'){
    body=tableHtml(['序号','设备','类型','事件'],run.logs.map(([device,kind,text],i)=>
      [i+1,device,eventNames[kind]||kind,text]),run.logs.length-1);
  }else if(rip){
    const desc=r=>!r||r[3]===16?'不可达':r[2]+' / '+r[3]+' 跳';
    const changes=Object.entries(run.rounds[round]).flatMap(([k,t])=>t.flatMap((r,i)=>{
      const previous=run.rounds[round-1]?.[k][i];
      return r[4]||(!round&&r[3]<16)?[[k,r[0],previous?desc(previous):'—',desc(r),r[1]]]:[];
    }));
    body=changes.length?tableHtml(['路由器','目的网络','更新前','本轮','下一跳'],changes):
      '<div class="empty">本轮路由表无变化，网络已收敛。</div>';
  }else if(panel==='hops'){
    const hops=run.hops.slice(0,e.hops);
    body=tableHtml(['路由器','出接口','下一跳','TTL 变化','IP 首部校验和','新帧 FCS'],
      hops.map(h=>[h.id,h.port,h.to,h.pre+' → '+(h.post??'未转发'),
        hex(h.before)+' → '+hex(h.after),h.accepted?h.crc:'丢弃']),hops.length-1);
  }else if(panel==='ports'){
    body=tableHtml(['设备','接口','IP 地址','MAC 地址','网络','对端','链路'],
      ports.map(p=>[...p.slice(0,6),run.down.includes(p[6])?'已断开':'正常']));
  }else if(panel==='chat'){
    body=tableHtml(['发送','接收','消息','长度','状态'],run.history.slice().reverse().map(m=>
      [m.source,m.target,m.received||m.message,m.size+' B',m.error||m.state]));
  }else body=packetView(e);
  $('inspect').innerHTML=body;
  const dump=$('inspect').querySelector('.dump');
  if(dump){
    const mark=dump.querySelector('mark');
    if(mark&&mark.getBoundingClientRect().bottom>dump.getBoundingClientRect().bottom)
      dump.scrollTop=mark.getBoundingClientRect().top-dump.getBoundingClientRect().top;
  }
  if(mode==='logs')$('inspect').scrollTop=$('inspect').scrollHeight;
}

function hex(n){return n==null?'—':'0x'+n.toString(16).toUpperCase().padStart(4,'0')}

function refresh(){
  for(const b of $('nav').children)b.classList.toggle('on',b.dataset.view===mode);
  for(const b of $('details').children)b.classList.toggle('on',b.dataset.panel===panel);
  $('details').style.display=mode==='lab'?'':'none';
  $('route').style.display=mode==='lab'?'':'none';
  draw();routeTable();timeline();inspect();
}

function jump(to,progress=.48){
  step=clamp(to,0,latest());
  frac=progress;
  const e=current();
  selected='';
  if(!e.node.startsWith('H'))router=e.node;
  binary=e.layer==='physical';
  refresh();
}

function selectPanel(name){
  mode='lab';round=lastRound();panel=name;refresh();
}

function setMode(name){
  stop();
  mode=name;
  round=mode==='rip'?0:lastRound();
  refresh();
}

function stop(){
  epoch++;
  playing=false;
  cancelAnimationFrame(timer);
  $('play').innerHTML=icon('play');
  $('play').setAttribute('aria-label','播放');
}

async function advance(){
  if(mode==='rip'){
    if(round<lastRound())round++;
    else if(!run.stable && !await request('round'))return false;
    refresh();
    return !(round===lastRound()&&run.stable);
  }
  if(step<latest()){
    jump(step+1,0);
  }else if(!run.stable){
    if(!await request('round'))return false;
    refresh();
    return !run.stable || !current().terminal;
  }else if(!current().terminal){
    if(!await request('next'))return false;
    jump(latest(),0);
  }
  return !current().terminal;
}

function play(){
  if(playing){stop();return}
  if(pending)return;
  const rip=mode==='rip';
  if(rip && round===lastRound() && run.stable){round=0;refresh()}
  else if(!rip && current().terminal){send(run.options);return}
  playing=true;
  const token=++epoch;
  $('play').innerHTML=icon('pause');
  $('play').setAttribute('aria-label','暂停');
  let last=performance.now(),f=rip?0:frac;
  async function tick(now){
    if(token!==epoch)return;
    const link=mode!=='rip'&&current().kind==='link'&&run.stable;
    f+=Math.min(120,now-last)*speed/(!run.stable?380:mode==='rip'?720:link?1390:750);
    last=now;
    if(f>=1){
      const more=await advance();
      if(token!==epoch)return;
      if(!more){stop();return}
      f=0;
      last=performance.now();
    }else if(mode!=='rip'&&run.stable){
      frac=f;
      if(link&&!matchMedia('(prefers-reduced-motion: reduce)').matches)packet();
    }
    timer=requestAnimationFrame(tick);
  }
  timer=requestAnimationFrame(tick);
}

async function bump(delta){
  stop();
  if(pending)return;
  if(delta>0)await advance();
  else if(mode==='rip'){round=Math.max(0,round-1);refresh()}
  else jump(step-1);
}

async function seek(stage){
  stop();
  if(pending)return;
  if(mode==='rip'){round=stage;refresh();return}
  const index=run.events.findIndex(e=>e.stage===stage);
  if(index>=0)jump(index);
  else if(await request('stage',{stage}))jump(latest());
}

async function toggleLink(link){
  if(pending)return;
  const resume=playing && (mode==='rip'||!run.events.at(-1).terminal);
  stop();
  if(!await request('link',{link}))return;
  $('scenario').value='manual';
  if(step!==latest())jump(latest());
  else refresh();
  notify(link+(run.down.includes(link)?' 已断开':' 已恢复')+'，正在更新路由表');
  if(resume){play();return}
  // 暂停时只推进路由学习，保证数据帧停在原位置。
  const token=epoch;
  async function exchange(){
    if(token!==epoch||pending||run.stable)return;
    if(await request('round')){
      refresh();
      if(!run.stable)setTimeout(exchange,Math.round(325/speed));
    }
  }
  setTimeout(exchange,300);
}

function popup(title,body){
  $('heading').textContent=title;
  $('body').innerHTML=body;
  $('popup').showModal();
}

function showFields(){
  stop();
  const e=current();
  let html='<p>'+esc(e.text)+'</p>';
  if(e.fields.length){
    html+=tableHtml(['字段','长度','值','含义'],e.fields.map(f=>[f.name,f.bits,f.value,f.meaning]));
    html+=e.checks.map(s=>'<p>'+esc(s)+'</p>').join('');
  }else{
    const rows=Object.values(packetData(e).fields).flat().filter(row=>row[0]!=='填充长度'||row[1]!=='0 B');
    html+=tableHtml(['字段','值'],rows);
    if(e.hops)html+=run.hops[e.hops-1].logs.map(s=>'<p>'+esc(s)+'</p>').join('');
  }
  popup(e.node+' · '+eventNames[e.kind]+'字段详情',html);
}

function showLinks(){
  stop();
  popup('链路管理','<p>点击下方链路可切换状态。已发到故障链路的帧会丢失，新的数据报按更新后的路由表转发。</p>'+
    '<div class="linklist">'+edges.map(k=>'<button data-toggle="'+k+'" class="'+(run.down.includes(k)?'off':'')+
    '"><b>'+k+'</b>'+(run.down.includes(k)?'恢复':'断开')+'</button>').join('')+'</div>');
}

async function send(options,auto=true){
  stop();
  if(!await request('start',options))return;
  $('composer').close();
  mode='lab';panel='packet';router=run.options.source==='H1'?'A':'E';
  jump(0,0);
  if(auto)play();
}

function validate(){
  const count=new TextEncoder().encode($('message').value).length;
  $('size').textContent=count+' / 1460 B';
  $('size').classList.toggle('fail',count>1460);
  $('send').disabled=$('single').disabled= count>1460 || !$('message').value.trim();
}

function compose(){
  stop();
  $('src').value=run.options.source;
  $('fault').value=run.options.fault;
  $('message').value=run.options.message;
  $('condition').textContent=run.down.length?'已断开 '+run.down.join('、'):'链路全部连通';
  $('hint').textContent=run.events.at(-1).terminal?'发送新消息将保留聊天记录。':'发送新消息会停止当前传输，保留链路状态。';
  validate();
  $('composer').showModal();
  $('message').focus();
  $('message').select();
}

function submit(auto){
  $('scenario').value='manual';
  send({source:$('src').value,message:$('message').value,fault:$('fault').value},auto);
}

function bind(){
  $('new').onclick=compose;
  $('message').oninput=validate;
  $('sendForm').onsubmit=e=>{e.preventDefault();submit(true)};
  $('single').onclick=()=>submit(false);
  $('play').onclick=play;
  $('reset').onclick=async()=>{
    stop();
    if(await request('reset')){
      mode='lab';router='A';panel='packet';speed=1;$('speed').textContent='1×';
      $('scenario').value='normal';jump(0,0);view3d(true);
    }
  };
  $('next').onclick=()=>bump(1);
  $('speed').onclick=()=>{speed=({'1':2,'2':4,'4':.5,'0.5':1})[speed];$('speed').textContent=speed+'×'};
  $('scenario').onchange=()=>{
    const preset=$('scenario').value;
    const down=preset==='cut'?['B-E']:preset==='detour'?['B-E','C-E']:[];
    send({message:run.options.message,source:preset==='reverse'?'H2':'H1',
          fault:['ttl','crc'].includes(preset)?preset:'normal',down});
  };
  $('progress').onclick=e=>{const b=e.target.closest('button');if(b)seek(Number(b.dataset.step))};
  $('nav').onclick=e=>{const b=e.target.closest('button');if(b)setMode(b.dataset.view)};
  $('details').onclick=e=>{const b=e.target.closest('button');if(b)selectPanel(b.dataset.panel)};
  $('inspect').onclick=e=>{
    const d=e.target.dataset;
    if(d.seg)selected=d.seg;
    else if(d.fmt)binary=d.fmt==='bin';
    else if(e.target.id==='more'){showFields();return}
    else return;
    inspect();
  };
  $('links').onclick=showLinks;
  $('body').onclick=e=>{
    const b=e.target.closest('[data-toggle]');
    if(b){$('popup').close();toggleLink(b.dataset.toggle)}
  };
  $('rerun').onclick=async()=>{
    stop();
    if(await request('learn')){setMode('rip');play()}
  };
  $('full').onclick=async()=>{
    try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}
    catch{notify('可按 F11 切换全屏')}
  };
  $('help').onclick=()=>{stop();$('guide').showModal()};
  document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());
  document.onkeydown=e=>{
    if(e.target.closest('select,input,textarea')||document.querySelector('dialog[open]'))return;
    if(e.key===' '&&!e.target.closest('button')){e.preventDefault();play()}
    else if(e.key==='ArrowRight')bump(1);
    else if(e.key==='ArrowLeft')bump(-1);
  };
}

window.addEventListener('DOMContentLoaded',async()=>{
  stop();
  if(await request('open')){bind();jump(latest())}
});
