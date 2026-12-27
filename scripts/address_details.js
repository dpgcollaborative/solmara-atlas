// Illustrations only. A roof fitting, shelter or tap adds no door to the register.
(() => {
  "use strict";
  const shade="#42362942", ink="#53483e", ivory="#fff2d6";
  function brushes(ctx) {
    function box(color,x,y,w,h) {
      ctx.fillStyle=color;
      ctx.fillRect(x,y,w,h);
    }
    function disc(color,x,y,r) {
      ctx.beginPath();
      ctx.arc(x,y,r,0,Math.PI*2);
      ctx.fillStyle=color;
      ctx.fill();
    }
    function path(x,y,...points) {
      ctx.beginPath();
      ctx.moveTo(x,y);
      for(let i=0;i<points.length;i+=2) ctx.lineTo(points[i],points[i+1]);
    }
    function face(color,...points) {
      path(...points);
      ctx.closePath();
      ctx.fillStyle=color;
      ctx.fill();
    }
    function line(color,width,...points) {
      path(...points);
      ctx.strokeStyle=color;
      ctx.lineWidth=width;
      ctx.stroke();
    }
    return {box,disc,face,line};
  }

  // Local x follows a wall, local y points inward. A door can be on either
  // return wall of an L. Project onto finite segments, not their extensions.
  function walls(ring,entry) {
    let n=ring.length;
    if(ring[n-2]===ring[0] && ring[n-1]===ring[1]) n-=2;
    const edges=[];
    let area=0;
    for(let i=0;i<n;i+=2) {
      const j=(i+2)%n,x=ring[i],y=ring[i+1],dx=ring[j]-x,dy=ring[j+1]-y;
      const w=Math.hypot(dx,dy);
      if(w<.01) return [];
      const ux=dx/w,uy=dy/w;
      const door=entry?Math.min(w,Math.max(0,(entry[0]-x)*ux+(entry[1]-y)*uy)):w/2;
      const distance=entry?Math.hypot(entry[0]-x-door*ux,entry[1]-y-door*uy):-w;
      area+=(x-ring[0])*dy-(y-ring[1])*dx;
      edges.push({x,y,w,ux,uy,door,distance});
    }
    if(!area) return [];
    for(const edge of edges) {
      edge.vx=-edge.uy*Math.sign(area);
      edge.vy=edge.ux*Math.sign(area);
    }
    return edges;
  }
  function clip(ctx,X,Y,ring) {
    ctx.beginPath();
    ctx.moveTo(X(ring[0]),Y(ring[1]));
    for(let i=2;i<ring.length;i+=2) ctx.lineTo(X(ring[i]),Y(ring[i+1]));
    ctx.closePath();
    ctx.clip();
  }
  function align(ctx,X,Y,z,{x,y,ux,uy,vx,vy}) {
    ctx.transform(z*ux,-z*uy,z*vx,-z*vy,X(x),Y(y));
  }

  function frontage({box,disc},edge,detail,seed,zoom) {
    const shop=detail==="awning";
    const w=Math.min(edge.w-.44,shop?5.4:8);
    if(w<1) return;
    const x=Math.min(edge.w-w-.22,Math.max(.22,edge.door-w/2));
    if(shop) {
      const cloth=["#26796e","#b75036","#485f7f","#d7952e"][Math.floor(seed*4)%4];
      const count=2*Math.ceil(w*.91)+1;
      box(shade,x+.12,.14,w,1.42);
      box(cloth,x,.29,w,1.41);
      if(zoom>=3) for(let j=1;j<count;j+=2) box(ivory,x+j*w/count,.29,w/count,1.41);
      box("#682e234a",x,.29,w,.29);
      box("#fff5dbaf",x,.57,w,.09);
      box("#6037267a",x,1.65,w,.13);
    } else {
      box("#785137",x,.19,w,1.66);
      box("#d8ad78",x+.09,.26,w-.18,1.47);
      if(zoom>=4) for(let u=.3;u<w-.1;u+=.27) box("#73492e80",x+u,.26,.055,1.44);
      box(shade,x+.07,.75,w-.1,.95);
      box(seed<.5?"#a26042":"#658482",x,.98,w,.85);
      box("#ffeccf99",x,.98,w,.1);
      const bays=Math.ceil(w/2.5);
      for(let j=0;j<=bays;j++) {
        const u=x+.14+j*(w-.28)/bays;
        disc(ink,u,.39,.135);
        disc(ivory,u,.4,.077);
      }
    }
  }

  // Each course turns the corners of both wings. Stagger the ends of the
  // palm bundles along the eaves so they do not read as metal corrugations.
  function thatch(ctx,X,Y,zoom,edges,seed) {
    const {line}=brushes(ctx);
    const depth=Math.min(...edges.map(e=>e.w))*.44;
    for(let i=0;i<edges.length;i++) {
      const edge=edges[i],prev=edges[(i+edges.length-1)%edges.length],next=edges[(i+1)%edges.length];
      ctx.save();
      align(ctx,X,Y,zoom,edge);
      const start=prev.vx*edge.ux+prev.vy*edge.uy,end=next.vx*edge.ux+next.vy*edge.uy;
      for(let y=.22;y<depth;y+=Math.max(.42,2.1/zoom)) {
        const a=y*start,b=edge.w+y*end;
        line("#653b2459",.14,a,y,b,y);
        line("#ffe5a986",.1,a,y+.1,b,y+.1);
        if(zoom>=7) for(let x=a+.12;x<b-.1;x+=.32) {
          const t=Math.sin(x*47+y*11+seed*27);
          line(t>0?"#ffe09b72":"#633d294b",.075,x,y-.12+t*.07,x+.08,y+.23);
        }
      }
      ctx.restore();
    }
  }

  window.roofDetails=function(ctx,X,Y,zoom,ring,material,detail,seed=0,entry,form) {
    if(!detail || detail==="plain" || zoom<1.6) return;
    const front=detail==="veranda" || detail==="awning";
    const edges=walls(ring,front?entry:null);
    if(edges.length<3) return;
    const edge=edges.reduce((a,b)=>a.distance<=b.distance?a:b);
    const i=edges.indexOf(edge),w=edge.w;
    const before=edges[(i+edges.length-1)%edges.length].w,after=edges[(i+1)%edges.length].w;
    const h=Math.min(before,after);
    if(!front && (w<3.2 || h<2.6)) return;
    ctx.save();
    clip(ctx,X,Y,ring);
    const {box,disc,line,face}=brushes(ctx);
    if(detail==="woven") {
      thatch(ctx,X,Y,zoom,edges,seed);
    } else {
      align(ctx,X,Y,zoom,edge);
      // The short adjacent wall gives the full depth of the main wing.
      // Keep hardware away from the hips and the valley of the return.
      const mid=w/2, ridge=h/2;
      if(front) {
        frontage({box,disc},edge,detail,seed,zoom);
      } else if(detail==="tank") {
        const x=mid,y=material==="concrete"?ridge:Math.max(1.09,h*.26);
        line("#51483db8",.14,x,y,x+1.12,y,x+1.12,.28);
        disc(shade,x+.27,y+.23,1.02);
        disc("#243e41",x,y,.98);
        disc("#7aaba3",x,y,.87);
        disc("#48736f",x,y,.74);
        disc("#264c4d",x-.17,y+.13,.34);
        disc("#a8c6b6",x-.17,y+.13,.22);
      } else if(detail==="solar") {
        const n=Math.min(5,Math.max(1,Math.floor(w*.48/1.12)));
        const y=material==="concrete"?ridge-.87:.35,d=Math.min(1.74,ridge-.48);
        const x=mid-n*.56;
        box(shade,x+.15,y+.18,n*1.12,d);
        box("#dfded0",x-.06,y-.06,n*1.12+.12,d+.12);
        for(let j=0;j<n;j++) {
          const a=x+j*1.12;
          box("#28465c",a+.04,y,1.04,d);
          face("#80b9ce65",a+.04,y,a+1.08,y,a+.04,y+d*.79);
          box("#a1c4cf",a+.04,y+d/2,1.04,.06);
          if(zoom>=7) box("#99bed480",a+.53,y,.05,d);
        }
      } else if(detail==="patched") {
        const x=mid+(seed-.5)*w*.30-.61,d=Math.min(ridge-.24,2.75);
        box("#51473770",x+.08,.28,1.26,d);
        box(seed<.58?"#c5c8bb":"#af7657",x,.17,1.26,d);
        box("#ede9d9",x+.09,.21,.08,d-.08);
        box("#61473d80",x+.77,.17,.1,d);
        if(zoom>=5) for(let j=1;j<6;j++) box("#524e463b",x+.21*j,.17,.048,d);
      } else if(detail==="vent") {
        // Match shadeRoof's two ridge endpoints, including its hip setback.
        const gable=form?form==="gable":material!=="thatch" && seed<(material==="metal" ? .47 : .28);
        const hip=gable?0:Math.min(w*.36,h*.44);
        const left=edges.length===6 && before>after ? edges[(i+4)%6].w/2 : hip;
        const right=w-(edges.length===6 && before<=after ? edges[(i+2)%6].w/2 : hip);
        const length=Math.min(w*.38,4.6,right-left-.32),x=(left+right-length)/2;
        if(length>.3) {
          box("#473b34a6",x+.12,ridge-.19,length,.69);
          box("#444f4e",x,ridge-.31,length,.62);
          if(zoom>=5) for(let u=.15;u<length;u+=.26) box("#a5ae9e",x+u,ridge-.29,.07,.58);
          box("#b9bcae",x-.06,ridge-.18,length+.12,.36);
          box(ivory,x-.06,ridge-.18,length+.12,.09);
        }
      }
    }
    ctx.restore();
  };

  window.drawShelter=function(ctx,X,Y,zoom,ring,kind,seed=0) {
    const edges=walls(ring);
    if(edges.length!==4) return;
    const w=edges[0].w,h=edges[1].w,m=w/2;
    const {box,disc,face,line}=brushes(ctx);
    const close=zoom>=3;
    ctx.save();
    clip(ctx,X,Y,ring);
    align(ctx,X,Y,zoom,edges[0]);
    if(kind==="tent" || kind==="tarp") {
      const tent=kind==="tent",e=tent?.46:.28;
      const light=tent?(seed<.5?"#fff0c8":"#f2dfb6"):(seed<.5?"#79a8ba":"#89acb7");
      const dark=tent?"#bb9667":"#406c82";
      const r=m+(tent?0:(seed-.5)*.8);
      // A folded fly at the entrance. The shorter return flap is at the rear.
      box(shade,e+.18,.12,w-2*e,h-.5);
      face(light,e,.47,r,.13,r,h-.15,e,h-.34);
      face(dark,r,.13,w-e,.47,w-e,h-.34,r,h-.15);
      face(tent?"#805f41":"#304c5d",r-.54,.46,r,.13,r+.54,.46);
      line(ivory,close?.12:.2,r,.14,r,h-.16);
      if(close) {
        for(const side of [-1,1]) {
          const anchor=m+side*(m-.1),edge=m+side*(m-e);
          for(const [y,stake] of [[.47,.12],[h*.52,h*.5],[h-.34,h-.1]]) {
            face("#fff6e341",edge,y,r,y-.23,r,y+.15);
            line("#594940",.07,edge,y,anchor,stake);
            disc(ink,anchor,stake,.09);
          }
          if(tent) {
            line("#79563366",.065,edge,.57,r,.84,edge,h*.52,r,h-.64,edge,h-.43);
            line("#f6e8cb",.09,edge,.48,edge,h-.35);
          }
        }
        if(!tent) {
          for(const y of [.66,h-.65]) {
            line(shade,.21,e,y+.1,r,y+.02,w-e,y+.12);
            line("#cd9e6d",.125,e,y,r,y-.08,w-e,y+.04);
          }
          line("#f7ecce",.07,e,.48,w-e,h-.34);
          line("#f7ecce",.07,w-e,.48,e,h-.34);
        }
      }
    } else if(kind==="core") {
      box("#795637",.12,.1,w-.24,h-.21);
      box("#d5aa79",.22,.19,w-.44,.66);
      box(seed<.5?"#b9c3bc":"#c5bbaa",.06,.77,m-.06,h-.85);
      box("#788886",m,.77,m-.06,h-.85);
      if(close) {
        for(const x of [.25,m,w-.25]) box("#62412a",x-.095,.14,.19,.59);
        for(let y=.95;y<h-.1;y+=.35) {
          box("#f2eee476",.11,y,w-.22,.075);
          box("#3d535742",.11,y-.09,w-.22,.06);
        }
        box("#6c4739ad",.09,.77,w-.18,.14);
        box("#865638",m-.15,.73,.3,h-.78);
        box(ivory,m-.13,.76,.1,h-.82);
      }
    } else if(kind==="water") {
      // Raised tank, apron and a two-tap stand facing the walk.
      box("#c7c0a9",.08,.08,w-.16,h-.16);
      disc(shade,m+.15,1.76,1.03);
      disc("#19545b",m,1.91,1.02);
      disc("#49a19e",m,1.91,.86);
      box("#215259",.29,.57,w-.58,.19);
      if(close) {
        disc("#8ac5bb",m,1.91,.7);
        disc("#25575c",m,1.91,.32);
        line("#e4c47f",.11,m,.92,m,.66);
        for(const x of [.69,w-.69]) {
          box("#83968f",x-.31,.14,.62,.34);
          line("#f5d490",.13,x,.72,x,.36);
          disc(ink,x,.39,.09);
        }
      }
    } else if(kind==="wash") {
      box("#774d37",.13,.14,w-.26,h-.25);
      for(const x of [.06,m+.04]) {
        box("#ede0bd",x,.1,m-.1,.54);
        box(x<m?"#b96b52":"#cb845f",x,.55,m-.1,h-.64);
        if(close) {
          box("#63372a75",x,.55,m-.1,.23);
          box("#567470",x+.2,.38,m-.5,.2);
          for(let u=.17;u<m-.1;u+=.26) box("#fff5d556",x+u,.8,.065,h-.98);
          disc(shade,x+.56,h-.64,.27);
          disc("#4b5048",x+.44,h-.51,.21);
          disc(ivory,x+.44,h-.51,.115);
        }
      }
    }
    ctx.restore();
  };
})();
