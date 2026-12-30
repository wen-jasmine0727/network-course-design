const edges=['H1-A','A-B','A-C','B-C','B-D','B-E','C-E','D-E','E-H2'];
const coords={H1:[102,316], A:[296,269], B:[455,144], C:[534,380], D:[703,115], E:[760,266], H2:[965,214]};
const names=Object.keys(coords);
let yaw=0, tilt=.435, flat=false, points={}, drag=null;
const fmt=n=>Math.round(n*100)/100;
const grad=(id,a,b,rot=0)=>'<linearGradient id="'+id+'" gradientTransform="rotate('+rot+' .5 .5)"><stop stop-color="'+a+'"/><stop offset="1" stop-color="'+b+'"/></linearGradient>';
function multi(id,colors,vertical=false){
 return '<linearGradient id="'+id+'" '+(vertical?'x1="0" x2="0" y1="0" y2="1"':'')+'>'+colors.map((c,i)=>'<stop offset="'+(i/(colors.length-1))+'" stop-color="'+c+'"/>').join('')+'</linearGradient>'
}
const glow=(id,c,alpha)=>'<radialGradient id="'+id+'"><stop stop-color="'+c+'" stop-opacity="'+alpha+'"/><stop offset="1" stop-color="'+c+'" stop-opacity="0"/></radialGradient>';
const blur=(id,size)=>'<filter id="'+id+'" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="'+size+'"/></filter>';
$('defs').innerHTML=multi('shell',['#30668c','#102749','#183c5f','#204768','#071729','#0d2b48','#5594b1'])+
multi('chassis',['#427294','#163458','#0e2342','#14365b','#091e38','#173551','#558eae'])+
multi('rim',['#69e5ff','#276587','#5e9cbb','#206085','#7dd7f6'])+
multi('glass',['#1c6796','#0c335c','#07192f'],true)+
multi('face',['#296290','#16446f','#0e2d4f'],true)+
multi('selected',['#1c82a0','#12628b','#0d405a'],true)+
grad('bevel','#7fd6ed','#245780',70)+grad('screen','#50bdd7','#244470',45)+grad('gold','#fff3b3','#ffb949',35)+
glow('cyan','#00daff',.52)+glow('spot','#2c75c3',.38)+glow('shade','#000713',.95)+glow('amber','#ffaa21',.78)+
blur('bloom',4)+blur('soft',1.7)+blur('radiance',9);
const path=(d,c,w=1,extra='')=>'<path d="'+d+'" stroke="'+c+'" stroke-width="'+w+'" fill="none" '+extra+'/>';
const rect=(x,y,w,h,c,r=0,extra='')=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+c+'" '+extra+'/>';
const oval=(x,y,rx,ry,c,extra='')=>'<ellipse cx="'+x+'" cy="'+y+'" rx="'+rx+'" ry="'+ry+'" fill="'+c+'" '+extra+'/>';
const group=(s,transform,attr='')=>'<g transform="'+transform+'" '+attr+'>'+s+'</g>';
const text=(x,y,t,c,size,attrs='')=>'<text x="'+x+'" y="'+y+'" font-size="'+size+'" fill="'+c+'" text-anchor="middle" '+attrs+'>'+t+'</text>';
const poly=(pts,fill,extra='')=>'<polygon points="'+pts.map(p=>p.join(',')).join(' ')+'" fill="'+fill+'" '+extra+'/>';
const range=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('');
function project(x,y,z=0){
 const a=yaw*Math.PI/180, dx=x-540,dy=(y-248)/.435;
 return [fmt(540+dx*Math.cos(a)-dy*Math.sin(a)),fmt(248+(dy*Math.cos(a)+dx*Math.sin(a))*tilt-z*Math.sqrt(1-tilt*tilt))]
}
function grid(){
 const p=(i,j)=>project(540+50*(i-j),248+13.6*(i+j)).join(' ');
 let s='',l='',dots='';
 for(let i=-29;i<=29;i++){
  let d='M'+p(i,-31)+' L'+p(i,31)+' M'+p(-31,i)+' L'+p(31,i);
  if(i%4==0) l+=d;else s+=d;
  for(let j=-27;j<28;j++){
   const [x,y]=project(540+50*(i-j),248+13.6*(i+j));
   if(x< -360||x>1440||y< -160||y>660)continue;
   if(i%4===0&&j%4===0)dots+='M'+(x-3)+' '+y+'h6M'+x+' '+(y-3)+'v6';
   else if((i*19+j*31)%7===0)dots+='M'+x+' '+y+'h1.7';
  }
 }
 return '<g opacity=".86">'+path(s,'#183753',.68)+path(l,'#22445e',.86)+path(dots,'#457c9a',1.15)+'</g>';
}
function band(r,top,height,fill){
 let ry=r*tilt;
 return '<path d="M'+(-r)+' '+top+'a'+r+' '+ry+' 0 0 0 '+(2*r)+' 0 v'+height+' a'+r+' '+ry+' 0 0 1 '+(-2*r)+' 0Z" fill="'+fill+'"/>';
}
function platform(selected,hot){
 const lit=hot||selected;
 let s=oval(0,7,112,94*tilt,'url(#shade)')+oval(0,1,105,98*tilt,lit?'url(#cyan)':'url(#spot)');
 if(selected){
   s+=oval(0,0,79,79*tilt,'#00d6ff0d','stroke="#4df8ff" stroke-width="1.3" stroke-dasharray="9 7"')+
       oval(0,0,71,71*tilt,'#00c8ff14','stroke="#2de9ff" stroke-width="1.8"')+
       oval(0,0,69,69*tilt,'none','stroke="#07f9ff" stroke-width="6" filter="url(#bloom)"');
 }
 s+=band(59,-3,6,'url(#chassis)')+oval(0,-3,59,59*tilt,'#0a233c','stroke="#407599" stroke-width="1.4"')+
  oval(0,-3,54,54*tilt,'none','stroke="'+(lit?'#20edff':'#5292d5')+'" stroke-width="2.2"')+
  oval(0,-3,54,54*tilt,'none','stroke="'+(lit?'#0bf3ff':'#3685ff')+'" stroke-width="6" filter="url(#bloom)"')+
  oval(0,-3,49,49*tilt,'#10263d','stroke="#254b6d"');
 return s;
}
function routerBody(selected,hot){
 const c=hot||selected?'#4dfcff':'#75aeed';
 let s=platform(selected,hot)+band(43,-23,15,'url(#shell)')+band(44,-12,2,c)+band(44,-11,3,c).replace('fill=', 'filter="url(#bloom)" fill=')+
 band(46,-39,24,'url(#chassis)')+band(46,-21,2,'#051528')+band(46,-37,2,'url(#rim)');
 for(let i=-4;i<=4;i++){
  let a=(i+.05)*.242,x=46*Math.sin(a),y=-29+46*tilt*Math.cos(a);
  let port=rect(-4,-4,8,8,'#051426',1,'stroke="#406681" stroke-width=".8"')+rect(-2.7,-2.2,5.4,2.3,(i%3===1||i===-3)?'#72ffdf':'#27608a',.4)+rect(-2.2,1,4.4,1,'#386184');
  s+=group(port,'translate('+x+','+y+') skewY('+(-a*23)+') scale('+Math.cos(a)+' 1)');
 }
 s+=oval(0,-39,46,46*tilt,'url(#bevel)','stroke="#82c7e3" stroke-width="1.4"')+
    oval(0,-39,43,43*tilt,'url(#'+(hot||selected?'selected':'face')+')','stroke="#163955"')+
    oval(0,-39,39,39*tilt,'none','stroke="'+c+'" stroke-width="1.1" opacity=".75"');
 const arrows=range(4,i=>group('<path d="M-3 5H3V19H10L0 32 -10 19H-3Z" fill="#e6fbff"/>','rotate('+(45+i*90)+')'));
 s+=group(arrows,'translate(0,-39) scale(1 '+tilt+') rotate('+yaw+')');
 return s;
}
function hostBody(side,hot){
 let s=platform(false,hot);
 const facing=side==='H1'?-1:1;
 let skew=facing*10+yaw*.55;
 let display=rect(-42,-79,85,60,'url(#screen)',5,'stroke="#74bad8" stroke-width="1.2"')+
 rect(-39,-77,79,55,'#061627',4)+rect(-36,-74,73,47,'url(#glass)',2,'stroke="#3b8cbe"')+
 path('M-35 -70H36 M-35 -34H36','#245575',.7)+
 range(3,i=>oval(-31+i*4,-71.8,.9,.9,['#ffcc72','#49e7dc','#78cfff'][i]))+
 path('M-31 -51h11l5 -7 6 14 7 -18 7 21 6 -10h18','#24eeff',4,'filter="url(#bloom)"')+
 path('M-31 -51h11l5 -7 6 14 7 -18 7 21 6 -10h18','#74faff',2.2)+
 range(15,i=>rect(-30+4*i,-32,2,2,i%3?'#29a0ce':'#91eaff'))+rect(-4,-24,9,1.3,'#5da5c4',1);
 s+=poly([[-21,-6],[5,-13],[22,-8],[-5,-2]],'url(#bevel)')+rect(-6,-23,13,16,'url(#chassis)',2)+
    group(display,'translate(0 -2) skewY('+skew+')')+
    group(rect(-24,-5,48,10,'#325878',1,'stroke="#659abe"')+range(10,i=>rect(-21+i*4.4,-3,3,5,'#10293f')),'translate(0 6) skewY('+skew+')');
 return s;
}
function device(k){
 let [x,y]=points[k], selected=k===router,hot=mode!=='rip'&&run.path.includes(k), host=k.startsWith('H');
 const color=selected?'#68f9ff':hot?'#d4faff':'#b0cfe8';
 let art;
 if(flat){
 art=oval(0,0,45,45,'url(#spot)')+oval(0,0,26,26,'#0e304a','stroke="'+color+'" stroke-width="2"')+text(0,7,k,color,21,'font-weight="700"');
 }else art=host?hostBody(k,hot):routerBody(selected,hot);
 let labY=flat?43:Math.max(39,tilt*63+13);
 if(!flat){
 const w=host?50:38;
 art+=rect(-w/2,labY-11,w,26,selected?'#10506a':'#0d2138',6,'class="marker" stroke="'+(selected?'#5af2ff':'#324d69')+'"')+
  text(0,labY+8,k,color,18,'font-weight="700"');
 }
 return group(art,'translate('+x+' '+y+')','class="device" data-id="'+k+'" '+(!host?'tabindex="0" role="button" aria-label="查看路由器 '+k+' 的路由表"':''));
}
function cable(link){
 const [a,b]=link.split('-');
 const desc=link+(run.down.includes(link)?' 恢复链路':' 断开链路');
 const hit=path('M'+points[a].join(' ')+'L'+points[b].join(' '),'transparent',17,'class="wire" pointer-events="stroke"');
 return '<g role="button" tabindex="0" data-link="'+link+'" aria-label="'+desc+'"><title>'+desc+'</title>'+wire(link)+hit+'</g>';
}
function wire(link){
 let [a,b]=link.split('-'),pts=points[a],end=points[b],d='M'+pts.join(' ')+'L'+end.join(' ');
 let from=run.path.indexOf(a),to=run.path.indexOf(b);
 let down=run.down.includes(link),on=mode!=='rip'&&from>=0&&to>=0&&Math.abs(from-to)===1;
 if(down){
  let x=(pts[0]+end[0])/2,y=(pts[1]+end[1])/2;
  return path(d,'#fa817c',2,'stroke-dasharray="8 7"')+oval(x,y,12,12,'#481f32','stroke="#fb776b"')+text(x,y+6,'×','#ffb099',20);
 }
 let s=path(d,'#050f20',10)+path(d,on?'#097eaf':'#294e71',6)+path(d,on?'#48edff':'#5689ad',on?3:1.8);
 if(on){
  s+=path(d,'#00d9ff',13,'filter="url(#radiance)" opacity=".68"')+path(d,'#41e9ff',5,'filter="url(#soft)"')+path(d,'#baffff',1.8);
  let st=from<to?pts:end,finish=from<to?end:pts,ang=Math.atan2(finish[1]-st[1],finish[0]-st[0])*180/Math.PI;
  s+=group(path('M-6 -5L0 0L-6 5M1 -5L7 0L1 5','#c8ffff',2.4),'translate('+(st[0]*.39+finish[0]*.61)+' '+(st[1]*.39+finish[1]*.61)+') rotate('+ang+')');
 }
 return s;
}
function draw(){
 if(!run)return;
 points=Object.fromEntries(names.map(k=>[k,project(...coords[k])]));
 const minY=Math.min(...names.map(n=>points[n][1]-(n[0]==='H'?92:63))),maxY=Math.max(...names.map(n=>points[n][1]+56));
 const offset=Math.max(0,22-minY)-Math.max(0,maxY-471);
 names.forEach(n=>points[n][1]+=offset);
 $('world').innerHTML=grid()+edges.map(cable).join('')+names.slice().sort((a,b)=>points[a][1]-points[b][1]).map(device).join('');
 packet();
}
function packet(){
 if(!run||mode==='rip'){$('parcel').innerHTML='';return}
 const e=run.events[step],p=points[e.node],q=points[e.peer]||p;
 if(!q)return;
 let t=.17+.66*frac,x=p[0]+t*(q[0]-p[0]),y=p[1]+t*(q[1]-p[1]);
 if(!e.peer){$('parcel').innerHTML=oval(p[0],p[1],66,flat?45:66*tilt,'none','stroke="#ffbe5b" stroke-width="2.7"');return}
 let box=oval(0,0,39,16,'url(#amber)')+path('M0 -10V-1','#ffdf93',1.6,'stroke-dasharray="2 2"')+
 oval(0,-22,46,46,'url(#amber)')+poly([[-15,-28],[0,-36],[15,-28],[0,-20]],'url(#gold)','stroke="#fffbd1"')+
 poly([[-15,-28],[0,-20],[0,-3],[-15,-11]],'#f98c21','stroke="#ffe5a0"')+
 poly([[0,-20],[15,-28],[15,-11],[0,-3]],'#ffbe42','stroke="#fff0b3"')+
 path('M-8 -32L8 -24V-18','#fff7ce',3);
 $('parcel').innerHTML=group(box,'translate('+x+' '+y+')','pointer-events="none"');
}
function view3d(enabled){
 flat=!enabled;tilt=.435;yaw=0;$('spin').classList.toggle('on',enabled);$('flat').classList.toggle('on',flat);$('drag').style.visibility=flat?'hidden':'visible';draw()
}
$('spin').onclick=()=>view3d(true);$('flat').onclick=()=>view3d(false);$('home').onclick=()=>view3d(!flat);
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
$('scene').onpointerdown=e=>{
 if(flat||e.target.closest('[data-id],[data-link]'))return;
 drag={x:e.clientX,y:e.clientY,a:yaw,h:tilt};
 $('scene').setPointerCapture(e.pointerId)
};
$('scene').onpointermove=e=>{
 if(!drag)return;
 yaw=clamp(drag.a+(e.clientX-drag.x)*.16,-16,16);
 tilt=clamp(drag.h-(e.clientY-drag.y)*.0012,.33,.475);draw()
};
$('scene').onlostpointercapture=()=>drag=null;
$('scene').onclick=e=>{const k=e.target.closest('[data-id]')?.dataset.id;const link=e.target.closest('[data-link]')?.dataset.link;if(link)toggleLink(link);else if(k?.startsWith('H'))selectPanel('ports');else if(k)chooseRouter(k)};
$('scene').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.stopPropagation();e.preventDefault();e.target.dispatchEvent(new MouseEvent("click",{bubbles:true}))}};
