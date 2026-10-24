const DATA={
pillow:[["Антиалергенна подушка Eco Light",1173,739,"Мікросатин"],["Подушка Memory Foam висока",3048,1829,"Трикотаж"],["Ортопедична подушка Aloe Vera",802,529,"EcoSilk"],["Пухова подушка Extra 90%",2057,1296,"Тік"]],
blanket:[["Пухова ковдра касетна Extra",6846,3697,"Сірий пух"],["Вовняна ковдра Gold Silk",1394,934,"Вовна"],["Антиалергенна ковдра Eco, демі",4885,977,"EcoSilk"],["Літня ковдра Eco Line",4345,869,"Мікросатин"]],
set:[["Комплект білизни, бязь, Light Gray",1693,999,"Бязь"],["Комплект Ranforce Elite",1903,1199,"Ранфорс"],["Комплект Stripe Emerald",1638,999,"Бязь"],["Комплект Black Stone",1638,999,"Бязь"]]};
const HUES=[["#26366b","#5d6fc0"],["#2f6f73","#6fb8b0"],["#7a4f8f","#b98bd0"],["#9a4a5e","#d98a9d"]];
const fmt=n=>n.toLocaleString("uk-UA")+" ₴";
let cart=[],favs=new Set();
const $=s=>document.querySelector(s);
function render(k){
  $("#grid").innerHTML=DATA[k].map((p,i)=>{const off=Math.round((1-p[2]/p[1])*100),id=k+i,h=HUES[i%4];
  return `<article class="card" style="--c1:${h[0]};--c2:${h[1]}"><span class="badge">−${off}%</span>
  <button class="fav" data-f="${id}" aria-pressed="${favs.has(id)}" aria-label="В обране">♥</button>
  <div class="ph" role="img" aria-label="Місце для фото товару"></div>
  <h3>${p[0]}</h3><div class="meta">Тканина: ${p[3]}</div>
  <div class="price"><b>${fmt(p[2])}</b><s>${fmt(p[1])}</s></div>
  <button class="buy" data-b="${k}:${i}">Купити</button></article>`}).join("");
}
function paint(){
  $("#cartN").textContent=cart.length;$("#favN").textContent=favs.size;
  $("#items").innerHTML=cart.length?cart.map((c,i)=>`<li><span>${c[0]}<br><small>${fmt(c[2])}</small></span><button data-r="${i}">Видалити</button></li>`).join(""):"<li>Кошик порожній. Додайте товар із каталогу.</li>";
  $("#sum").textContent=fmt(cart.reduce((s,c)=>s+c[2],0));
}
function cartOpen(o){$("#drawer").classList.toggle("open",o);$("#scrim").classList.toggle("open",o)}
document.addEventListener("click",e=>{
  const t=e.target.closest("[data-t]"),b=e.target.closest("[data-b]"),f=e.target.closest("[data-f]"),r=e.target.closest("[data-r]");
  if(t){document.querySelectorAll(".tab[data-t]").forEach(x=>x.setAttribute("aria-selected",x===t));render(t.dataset.t)}
  if(b){const[k,i]=b.dataset.b.split(":");cart.push(DATA[k][i]);paint();cartOpen(true)}
  if(f){const id=f.dataset.f;favs.has(id)?favs.delete(id):favs.add(id);f.setAttribute("aria-pressed",favs.has(id));paint()}
  if(r){cart.splice(+r.dataset.r,1);paint()}
});
$("#cartBtn").onclick=()=>cartOpen(true);$("#closeCart").onclick=$("#scrim").onclick=()=>cartOpen(false);
$("#checkout").onclick=()=>{$("#items").innerHTML="<li>Тут підключіть форму оформлення та оплату.</li>"};
document.addEventListener("keydown",e=>{if(e.key==="Escape")cartOpen(false)});
render("pillow");paint();