// The dashboard's own 3D picture: the logo as a real shape made of dots. Dots belong to it and to the universe; everything else on the dashboard is plain.
// One draw call of dots and one soft light, no blur pass, so it stays light.
const Room = (() => {
  const scene = new T.Scene(), cam = new T.PerspectiveCamera(34, 1, .1, 80), at = new T.Vector3(0, 3.7, 0), speed = new T.Vector3(), want = new T.Vector3(), v = new T.Vector3(), plane = new T.Plane(), hit = new T.Vector3(); scene.background = new T.Color('#050506');
  const all = { t: { value: 0 }, you: { value: 0 }, he: { value: 0 }, think: { value: 0 }, px: { value: 1 }, gone: { value: 0 } };
  const dots = (geo, vertexShader, own, order) => { const m = new T.ShaderMaterial({ uniforms: { ...all, ...own }, transparent: true, depthWrite: false, depthTest: false, vertexShader: 'uniform float t,you,he,think,px,gone;varying float b;\n' + vertexShader, fragmentShader: 'varying float b;void main(){float a=smoothstep(.5,.34,length(gl_PointCoord-.5));if(a<.02||b<.01)discard;gl_FragColor=vec4(vec3(1.),a*min(1.,b));}' }), p = new T.Points(geo, m); p.frustumCulled = false; p.renderOrder = order; scene.add(p); return p; };

  // ---- the logo. Most dots lie on the front, the rest are its sides, so it has a real thickness when it turns.
  const face = (() => {
    const n = 13000, c = document.createElement('canvas'); c.width = 460; c.height = 400; const g = c.getContext('2d', { willReadFrequently: true }); g.translate(-32, -56); g.fill(new Path2D(LOGO)); g.beginPath(); g.arc(232, 256, 50, 0, TAU); g.fill();
    const D = g.getImageData(0, 0, 460, 400).data, p = new Float32Array(n * 3), r = new Float32Array(n * 3), R = seeded(11), inn = (x, y) => x >= 0 && y >= 0 && x < 460 && y < 400 && D[((y | 0) * 460 + (x | 0)) * 4 + 3] > 128; let i = 0;
    while (i < n) { const x = R() * 460, y = R() * 400; if (!inn(x, y)) continue; const edge = !(inn(x - 5, y) && inn(x + 5, y) && inn(x, y - 5) && inn(x, y + 5)), side = edge && R() < .72; if (!edge && R() < .4) continue; p.set([(x - 230) / 400, (200 - y) / 400, side ? (R() - .5) * .17 : .085 + (R() - .5) * .012], i * 3); r.set([R(), Math.hypot(x - 200, y - 200) < 55 ? 1 : 0, side ? .5 : 1], i * 3); i++; }
    const G = new T.BufferGeometry(); G.setAttribute('position', new T.BufferAttribute(p, 3)); G.setAttribute('r', new T.BufferAttribute(r, 3)); const m = { value: new T.Vector2(9, 9) };
    const VS = `attribute vec3 r;uniform vec2 m,push;uniform vec4 to;
void main(){vec3 p=position;vec2 e=vec2(-.075,0.),q=p.xy-e;float d=length(q);vec2 n=q/(d+.0001);float a=r.x*6.283;p+=vec3(sin(t*.7+a*3.),cos(t*.6+a*5.),sin(t*.5+a))*.0028;
float o1=sin(d*30.-t*9.),i1=sin(d*30.+t*8.);if(r.y>.5){p.xy=e+q*(1.+he*.36+you*.1*i1);}else{p.xy+=n*(he*.024*o1+you*.018*i1);p.z+=(he*o1+you*i1)*.05;}
if(r.x>.94)p.xy+=n*(he*.15+you*.05)*(r.x-.94)*15.;float g=think*max(0.,sin(atan(q.y,q.x)-t*3.4));p.z+=g*.05;
vec2 o=p.xy-m;float w=exp(-dot(o,o)*55.);float k=fract(r.x*7.),j=fract(r.x*53.),z=fract(r.x*31.)*6.283;p.xy+=(push*(.15+.85*k)+length(push)*vec2(cos(z),sin(z))*j*.7)*w*.12;p+=vec3(sin(a*7.),r.x*1.4-.2,cos(a*9.))*gone*gone*.9;
b=(.5+.38*r.x)*(r.z>.7?1.:.42)+he*.3*max(0.,o1)+you*.35*max(0.,i1)+g*.5;vec4 W=modelMatrix*vec4(p,1.);
if(r.x<.13&&to.w>0.&&to.w<1.){float q=fract(a*7.),f=clamp(to.w*1.7-q*.7,0.,1.),s=sin(f*3.1416);s*=s;W.xyz=mix(W.xyz,to.xyz+vec3(sin(a*31.),cos(a*47.),sin(a*13.))*vec3(1.5,.5,.3)*fract(a*3.),s);W.y+=s*(1.-s)*1.4;b=max(b,.95*s);}
b*=1.-gone;vec4 c=viewMatrix*W;gl_Position=projectionMatrix*c;gl_PointSize=max(1.3,(.026+.02*r.x)*px/-c.z);}`;
    const to = { value: new T.Vector4(0, 0, 0, 0) }, main = dots(G, VS, { m, to, push: { value: LOOK.push } }, 5); return { main, m, to, size: 3.7 };
  })();

  const halo = (() => { const c = document.createElement('canvas'); c.width = c.height = 128; const h = c.getContext('2d'), g = h.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, 'rgba(255,255,255,.42)'); g.addColorStop(.45, 'rgba(255,255,255,.12)'); g.addColorStop(1, 'rgba(255,255,255,0)'); h.fillStyle = g; h.fillRect(0, 0, 128, 128); const s = new T.Sprite(new T.SpriteMaterial({ map: new T.CanvasTexture(c), transparent: true, depthWrite: false, depthTest: false, blending: T.AdditiveBlending })); s.renderOrder = 0; s.position.copy(at); scene.add(s); return s; })();

  // ---- the dots of a symbol, for the universe
  const shapes = new Map(), shape = (id, paths, solid, box) => { if (shapes.has(id)) return shapes.get(id); const c = document.createElement('canvas'); c.width = c.height = 144; const g = c.getContext('2d', { willReadFrequently: true }); if (id === 'eye') { g.scale(.3, .3); g.translate(-22, -16); g.fill(new Path2D(LOGO)); g.beginPath(); g.arc(232, 256, 50, 0, TAU); g.fill(); } else { const [x, y, w, h] = box ?? [0, 0, 24, 24], k = 144 / Math.max(w, h); g.scale(k, k); g.translate(-x, -y); if (solid) for (const p of paths) g.fill(new Path2D(p), 'evenodd'); else g.lineWidth = 1.7; g.lineCap = g.lineJoin = 'round'; if (!solid) for (const p of paths) g.stroke(new Path2D(p)); } const D = g.getImageData(0, 0, 144, 144).data, L = []; for (let i = 0; i < 144 * 144; i++) if (D[i * 4 + 3] > 128) L.push([(i % 144) / 144 - .5, .5 - (i / 144 | 0) / 144]); shapes.set(id, L); return L; };
  let sway = 0, nod = 0, mode = 'home', pulse = 1, size = 3.7, work = 0; const e3 = new T.Euler();
  // Where the logo is: big in the middle, or to the side of a page.
  const SEAT = { home: [0, 3.7, 0, 3.7], page: [-3.35, 4, .4, 2.5] }, SMALL = { home: [0, 4.5, 0, 1], page: [0, 5.5, -1, .55] };
  function glide(dt) {
    const ph = LOOK.phone, S = (ph ? SMALL : SEAT)[mode], k = ease(dt, 2.3), big = ph ? Math.min(3.1, 5.1 * LOOK.W / LOOK.H) * S[3] : S[3]; want.set(S[0], S[1], S[2]); v.copy(at); at.lerp(want, k); size += (big - size) * k; face.size = size; if (dt > 0) speed.lerp(v.subVectors(at, v).divideScalar(dt), ease(dt, 7));
    pulse = Math.min(1, pulse + dt / 1.7); face.to.value.w = LOOK.mo ? pulse % 1 : 0;
  }
  return { scene, cam, face, at, shape, work: 0, get mode() { return mode; },
    // opening something: the logo glides, and a stream of its dots goes ahead and comes back
    go(m) { if (m === mode) return; mode = m; pulse = 0; const ph = LOOK.phone; m === 'page' ? face.to.value.set(ph ? 0 : 2.4, ph ? 3 : 3.6, .6, 0) : face.to.value.set(0, .7, 2.6, 0); },
    get flying() { return pulse < 1 || speed.lengthSq() > .001; },
    size() { const ph = LOOK.phone, a = LOOK.W / LOOK.H; cam.aspect = a; cam.position.set(0, ph ? 3.1 : 3.35, ph ? 15.5 : 14.2); cam.lookAt(0, ph ? 2.45 : 2.55, 0); cam.updateProjectionMatrix(); cam.updateMatrixWorld(); },
    over(ray) { return ray.ray.distanceToPoint(at) < face.size * .56; },
    // gone: 0 = here, 1 = blown away, on the way to the universe
    step(dt, voice, gone) {
      const mo = LOOK.mo, t = LOOK.t, P = LOOK.ptr.x > 1 ? [0, 0] : [LOOK.ptr.x, LOOK.ptr.y]; sway += (P[0] - sway) * ease(dt, 1.8); nod += (P[1] - nod) * ease(dt, 1.8); all.t.value = t * mo; all.you.value = voice.you * mo; all.he.value = voice.he * mo; work += (this.work - work) * ease(dt, 1.5); all.think.value = Math.max(voice.think, work * .4, .1) * mo; glide(dt); all.gone.value = gone; all.px.value = LOOK.H * LOOK.dpr / (2 * Math.tan(cam.fov * Math.PI / 360));
      e3.set((-nod * .1 + Math.sin(t * .23) * .05) * mo, (sway * .3 + Math.sin(t * .32) * .2 - speed.x * .16) * mo, (Math.sin(t * .19) * .025 - speed.x * .035) * mo); { const p = face.main; p.position.copy(at); p.position.y += Math.sin(t * .55) * .05 * mo; p.scale.setScalar(face.size); p.rotation.copy(e3); p.updateMatrixWorld(); }
      halo.position.copy(at); halo.scale.setScalar(face.size * (2.5 + voice.he * .5 + voice.you * .3)); halo.material.opacity = (.2 + voice.he * .22 + voice.you * .15) * (1 - gone);
      if (LOOK.ray) { plane.setFromNormalAndCoplanarPoint(v.set(0, 0, 1).applyEuler(e3), at); if (LOOK.ray.ray.intersectPlane(plane, hit)) { face.main.worldToLocal(hit); face.m.value.set(hit.x, hit.y); } }
    } };
})();
