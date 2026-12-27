// The Spatium view: everything you have as a universe you can fly around in. Loaded the first time it is opened, and only drawn while it is open.
// A subject is a galaxy, a group is a smaller system inside it, a project is a planet, each thing to do is a moon, and each agent is a small bubble, close to the others in its group. A ring means there is more inside.
// Everything is smooth glass with fine lines, without names and without dots. Point at something and it turns into a round button with its symbol, with the name under it. The orbits bend a little away from a moving pointer.
// Corvigilium is the centre. Names, order and symbols come from the project list, so nothing here is made up; only the soft light of the galaxies is decoration.
const Uni = (() => {
  const scene = new T.Scene(), cam = new T.PerspectiveCamera(42, 1, .05, 1500), all = { t: { value: 0 }, px: { value: 1 }, on: { value: 0 }, m: { value: new T.Vector3(9, 9, 1) }, win: { value: new T.Vector2(1, 1) }, push: { value: LOOK.push } }, UP = new T.Vector3(0, 1, 0), v = new T.Vector3(), w = new T.Vector3();
  scene.background = new T.Color('#050506');
  const PLANET = .5, STEP = .8, hash = s => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return (h >>> 0) % 2147483646 + 1; };
  // win: the window in real pixels. All colours are multiplied by how much they cover, so an edge never gets a dark line.
  const mat = (vertexShader, fragmentShader, own) => new T.ShaderMaterial({ glslVersion: T.GLSL3, uniforms: { ...all, ...own }, transparent: true, premultipliedAlpha: true, depthWrite: false, depthTest: false, side: T.DoubleSide, vertexShader: 'uniform float t,px,on;uniform vec3 m;uniform vec2 push,win;\n' + vertexShader, fragmentShader: 'uniform float t,on;out vec4 o;\n' + fragmentShader });
  const mesh = (G, m, order = 1) => { const p = new T.Mesh(G, m); p.frustumCulled = false; p.renderOrder = order; return p; };
  const SQUARE = new T.PlaneGeometry(2, 2), strip = n => { const p = new Float32Array((n + 1) * 6), I = []; for (let i = 0; i <= n; i++) { p.set([i / n, -1, 0, i / n, 1, 0], i * 6); if (i < n) I.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 2, i * 2 + 1, i * 2 + 3); } const G = new T.BufferGeometry(); G.setAttribute('position', new T.BufferAttribute(p, 3)); G.setIndex(I); return G; }, LINE = strip(256), SHORT = strip(24);

  // ---- a ball: dark glass with a few fine lines round it, also those on the far side. The graphics card works out every pixel, so it is as sharp when it is small as when it fills the window.
  // form: 0 is the ball, 1 is the round button with its symbol. The same planets as in Spatium, the theme for the browser.
  const KIND = { moon: 7, agent: 9 }, ballMat = (id, sign, own) => mat(`uniform float r,form,ring,spin;uniform vec3 sun;uniform mat3 tilt;out vec2 vP;flat out vec3 L;flat out mat3 turned,seen;flat out float fine;
void main(){vec4 e=viewMatrix*vec4(modelMatrix[3].xyz,1.);vec3 to=sun-modelMatrix[3].xyz;L=normalize((length(to)<.01?vec3(0.):normalize(mat3(viewMatrix)*to))+vec3(-.3,.55,.6));float a=t*spin,c=cos(a),s=sin(a);seen=mat3(viewMatrix)*tilt;turned=seen*mat3(c,0.,-s,0.,1.,0.,s,0.,c);
fine=smoothstep(6.,20.,r*px/max(.05,-e.z));vP=position.xy*mix(1.6,2.25,ring);e.xy+=vP*r;gl_Position=projectionMatrix*e;}`, `in vec2 vP;flat in vec3 L;flat in mat3 turned,seen;flat in float fine;uniform float form,ring,seed,dim,hot;uniform int kind;uniform sampler2D sign_;
float lines(float f){float w=max(fwidth(f),1e-5);return clamp(1.15-abs(fract(f-.5)-.5)/w,0.,1.)*smoothstep(.42,.16,w);}
float hills(vec3 p,float s){return sin(p.x*2.3+s)*cos(p.y*2.9+s*1.7)+.6*sin(p.z*3.4+s*2.3+p.x*1.6)+.3*sin(p.y*5.1+p.z*3.+s);}
float bands(vec3 p,float many,float bend){return asin(clamp(p.y,-1.,1.))*many+bend*(sin(p.x*2.6+seed)+.6*sin(p.z*3.7+seed*2.))+.5;}
float craters(vec3 p){float A=0.;for(int i=0;i<5;i++){float q=float(i)+seed,y=1.-2.*fract(q*.7548777+.13),a=6.2831853*fract(q*.5698403),k=sqrt(1.-y*y),size=.16+.26*fract(q*.371),d=acos(clamp(dot(p,vec3(cos(a)*k,y,sin(a)*k)),-1.,1.))/size,w=max(fwidth(d),1e-5);A=max(A,clamp(1.15-abs(d-1.)/w,0.,1.)*smoothstep(.9,.3,w));}return A;}
float pattern(vec3 p){if(kind==0)return lines(bands(p,2.7,.2));if(kind==1)return lines(bands(p,2.,.05));if(kind==2)return lines(hills(p,seed)*1.25);if(kind==3)return max(lines(atan(p.x,p.z)*1.5915494),lines(bands(p,1.5915494,0.)-.5));if(kind==4)return lines(hills(p*.9,seed)*1.5+.5);if(kind==5)return lines(bands(normalize(p+vec3(0.,.35*p.x,0.)),2.3,.35));if(kind==6)return lines(bands(p,2.3,.45));if(kind<9)return craters(p);return 0.;}
vec2 over(vec2 a,vec2 b){return a+b*(1.-a.y);}
vec2 circle(float side){vec3 up=seen[1];float f=up.z<0.?min(up.z,-.09):max(up.z,.09),z=-dot(up.xy,vP)/f;vec3 P=vec3(vP,z);float r=length(P),w=max(fwidth(r),1e-5),along=dot(P,L),lit=mix(1.,smoothstep(.8,1.2,sqrt(max(0.,dot(P,P)-along*along))),smoothstep(0.,-.8,along));if(z*side<0.)return vec2(0.);
float band=smoothstep(1.46-w,1.46+w,r)*smoothstep(2.12+w,2.12-w,r)*(1.-.8*(smoothstep(1.84-w,1.84+w,r)*smoothstep(1.92+w,1.92-w,r))),edge=0.;for(int i=0;i<4;i++)edge=max(edge,clamp(1.15-abs(r-vec4(1.46,1.84,1.92,2.12)[i])/w,0.,1.));edge*=smoothstep(.16,.04,w);
float light=(band*.2+edge*.5)*mix(.25,1.,lit)*(.75+.5*smoothstep(-1.,1.,dot(P/r,L)));return vec2(light*dim,max(band*.5,light))*(1.-form)*ring;}
void main(){float px1=fwidth(vP.x),d=length(vP),cover=clamp((1.-d)/px1+.5,0.,1.),z=sqrt(max(0.,1.-d*d));vec3 n=vec3(vP,z)/max(1.,d);
float day=smoothstep(-.35,1.,dot(n,L)),rim=pow(1.-n.z,3.5),near=pattern(n*turned),far=pattern(vec3(n.xy,-n.z)*turned);bool bubble=kind==9;
float glass=.045+.27*day*day+.13*rim*(.3+day)+.17*pow(max(0.,dot(n,normalize(L+vec3(0.,0.,1.4)))),12.)*day,ink=fine*smoothstep(.02,.3,n.z)*(near*(.24+.6*day)+far*.1*(1.-.6*day));if(bubble)glass=.03+.4*rim*(.4+day)+(.75+.2*sin(t*1.4+seed))*exp(-d*d*13.)+.3*pow(max(0.,dot(n,normalize(L+vec3(0.,0.,1.4)))),30.);
float world=(glass+ink*(1.-glass))*dim*(1.+.3*hot);vec2 at=vP/.74*.5+.5;float S=texture(sign_,at).a*step(max(abs(at.x-.5),abs(at.y-.5)),.5);
float button=mix(.055,.17,smoothstep(-1.,1.,.9*vP.y-.25*vP.x))+.1*rim*smoothstep(-.2,1.,vP.y);button=mix(button,.96,S*smoothstep(.25,1.,form));
float edge=clamp(1.35-abs(d-1.+px1)/(px1*1.1),0.,1.)*mix(.16+.5*day+(bubble?.15:0.),.5,form)*mix(dim,1.,form),light=max(mix(world,button,form),edge);
vec2 A=vec2(light,1.)*cover;A+=vec2(1.,0.)*.2*form*exp(-max(0.,d-1.)*6.)*(1.-cover)*smoothstep(1.55,1.2,d);if(ring>0.&&form<1.)A=over(circle(1.),over(A,circle(-1.)));o=vec4(vec3(A.x),A.y)*on;}`,
  { r: { value: .5 }, form: { value: 0 }, ring: { value: 0 }, spin: { value: .12 }, sun: { value: new T.Vector3() }, tilt: { value: new T.Matrix3().setFromMatrix4(new T.Matrix4().makeRotationFromQuaternion(tiltOf(id, .45))) }, seed: { value: hash(id) % 89 }, kind: { value: hash(id) % 7 }, dim: { value: 1 }, hot: { value: 0 }, sign_: { value: sign ?? null }, ...own });
  // ---- the soft light of a galaxy: two arms without a single dot. A little noise, far too weak to see, keeps the dark even.
  const haze = R => mat('out vec2 q;void main(){q=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position.x,0.,position.y,1.);}', `in vec2 q;uniform float hot;void main(){float r=length(q);if(r>1.)discard;float a=atan(q.y,q.x)-2.4*log(r+.12)-t*.02,arm=pow(.5+.5*cos(2.*a),2.2),b=(.17*arm+.03)*pow(1.-r,1.3)*smoothstep(.02,.3,r)*(1.+.8*hot)*on;b+=(fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233)))*43758.5)-.5)/255.;o=vec4(vec3(max(0.,b)),0.);}`, { hot: { value: 0 } });
  // ---- a line of the same width wherever it is. An orbit is brightest just behind what travels in it.
  const line = (where, light, own) => mat(`${where}out float side,b;void main(){vec4 A=viewMatrix*vec4(at(position.x),1.),P=projectionMatrix*A,Q=projectionMatrix*viewMatrix*vec4(at(position.x+.003),1.);vec2 k=(Q.xy/Q.w-P.xy/P.w)*win;k/=max(1e-5,length(k));float wide=1.6;side=position.y*wide;b=light(position.x)*on*smoothstep(.4,2.,-A.z);
vec2 q=P.xy/P.w-m.xy;q.x*=m.z;vec2 d=push*exp(-dot(q,q)*45.)*.1;P.xy+=(vec2(-k.y,k.x)*position.y*wide*2./win+vec2(d.x/m.z,d.y))*P.w;gl_Position=P;}`.replace('out float', `${light}out float`), 'in float side,b;void main(){o=vec4(b*clamp(1.1-abs(side),0.,1.));}', own);
  const orbitMat = o => line('uniform float a,e,here,hot,calm;uniform mat3 q;vec3 at(float u){float E=u*6.2831853;return modelMatrix[3].xyz+q*vec3((cos(E)-e)*a,0.,sin(E)*a*sqrt(1.-e*e));}\n', 'float light(float u){float back=fract(here-u);return calm*(.13+(.55+.3*hot)*exp(-back*7.)*smoothstep(0.,.004,back));}\n', { a: { value: o.a }, e: { value: o.e }, here: { value: 0 }, hot: { value: 0 }, calm: { value: 1 }, q: { value: new T.Matrix3().setFromMatrix4(new T.Matrix4().makeRotationFromQuaternion(o.q)) } });
  // ---- threads between agents that belong together, with light running along them
  const threads = Array.from({ length: 24 }, () => { const l = mesh(SHORT, line('uniform vec3 from,to;vec3 at(float u){return mix(from,to,u)+vec3(0.,.12*sin(u*3.1416),0.);}\n', 'uniform float bright;float light(float u){float back=fract(t*.22-u);return bright*sin(clamp(u,0.,1.)*3.1416)*(.3+.6*exp(-back*5.));}\n', { from: { value: new T.Vector3() }, to: { value: new T.Vector3() }, bright: { value: 1 } }), 2); l.visible = false; scene.add(l); return l; });

  // ---- the system: who circles whom, and how far out. Each orbit is an ellipse with the middle in one focal point, in its own plane.
  let root = null, nodes = new Map(), key = '', folk = [], time = 0; const world = new T.Group(); scene.add(world);
  const tiltOf = (id, much) => { const h = hash(id); return new T.Quaternion().setFromEuler(new T.Euler(((h % 97) / 97 - .5) * 2 * much, (h % 89) / 89 * TAU, ((h % 83) / 83 - .5) * 2 * much)); };
  const at = (o, M, out) => /* gives how far round it is, as a part of the whole turn */ { let E = M; for (let i = 0; i < 5; i++) E -= (E - o.e * Math.sin(E) - M) / (1 - o.e * Math.cos(E)); out.set((Math.cos(E) - o.e) * o.a, 0, Math.sin(E) * o.a * Math.sqrt(1 - o.e * o.e)).applyQuaternion(o.q); return E / TAU % 1; };
  function lay(n, depth) {
    n.kids.forEach(k => lay(k, depth + 1)); n.depth = depth;
    n.size = !n.kids.length ? PLANET : depth === 0 ? 4.6 : depth === 1 ? 1.9 : 1.15; let edge = n.kids.length ? n.size * .75 : 0;
    if (depth === 0) { // the galaxies share one pace and one distance, so they never meet, however many there are
      const out = n.kids.filter(k => k.kids.length), near = n.kids.filter(k => !k.kids.length), least = Math.max(...out.map(k => k.reach), 0) * .7; out.forEach(k => { const f = least / k.reach; if (f > 1) { k.kids.forEach(c => c.orbit.a *= f); k.reach = least; } }); /* a subject with few projects is still a proper galaxy */ near.forEach(k => edge = ring(k, edge, .3)); const big = Math.max(...out.map(k => k.reach), 4), D = Math.max(edge + big + 3, big / Math.sin(Math.PI / Math.max(3, out.length)) * 1.12);
      out.forEach((k, i) => k.orbit = { a: D, e: .04, q: tiltOf('space', .12).multiply(new T.Quaternion().setFromEuler(new T.Euler(((i % 3) - 1) * .2, 0, ((i % 2) - .5) * .22))), M: i / out.length * TAU, n: .004 }); n.reach = D + big;
    } else { n.kids.forEach(k => edge = ring(k, edge, depth === 1 ? .22 : .4)); n.reach = n.kids.length ? edge : STEP; }
  }
  const ring = (k, edge, much) => { const h = hash(k.id), e = .03 + (h % 71) / 71 * .07, a = (edge + .12 + k.reach) / (1 - e); k.orbit = { a, e, q: tiltOf(k.id, much), M: (h % 61) / 61 * TAU, n: .55 / a ** 1.5 }; return a * (1 + e) + k.reach; };
  const drop = o => { o.traverse(x => { if (x.geometry && ![SQUARE, LINE, SHORT].includes(x.geometry)) x.geometry.dispose(); x.material?.dispose(); }); o.removeFromParent(); };
  // tree: { id, name, means, icon, shape, kids, state, tasks, open }
  function build(tree, agents) {
    const sketch = n => [n.id, n.name, n.icon, n.kids.map(sketch)], k = JSON.stringify(sketch(tree)), fresh = k !== key;
    if (fresh) {
      key = k; [...world.children].forEach(drop); nodes = new Map(); root = tree; lay(root, 0);
      const make = (n, up) => {
        const g = n.g = new T.Group(); n.up = up; nodes.set(n.id, n); (up ? up.g : world).add(g); n.pos = new T.Vector3(); n.body = new T.Group(); g.add(n.body); n.moons = [];
        n.mat = ballMat(n.id, n.shape, { ring: { value: up && n.kids.length ? 1 : 0 } }); n.ball = mesh(SQUARE, n.mat); n.body.add(n.ball); if (up && n.kids.length) n.mat.uniforms.kind.value = hash(n.id) % 2 * 5; // calm bands inside a ring
        if (n.depth === 1 && n.kids.length) { const d = mesh(SQUARE, haze(), 0); d.quaternion.copy(tiltOf(n.id, .22)); d.scale.setScalar(n.reach * 1.15); g.add(d); n.haze = d.material; }
        n.kids.forEach(c => { c.path = orbitMat(c.orbit); g.add(mesh(LINE, c.path)); make(c, n); });
      }; make(root, null); if (!nodes.has(goal.id)) goal.id = root.id;
    }
    // what changes often: the moons, what is paused, and who is at work
    const live = n => { const m = nodes.get(n.id); m.state = n.state; m.tasks = n.tasks ?? []; m.open = n.open; m.means = n.means; if (!m.kids.length) m.mat.uniforms.dim.value = m.state === 'active' ? 1 : .42; const want = Math.min(6, m.tasks.length); while (m.moons.length > want) drop(m.moons.pop()); while (m.moons.length < want) { const b = mesh(SQUARE, ballMat(m.id + m.moons.length, null, { kind: { value: KIND.moon }, r: { value: .085 } })); m.g.add(b); m.moons.push(b); } n.kids.forEach(live); }; live(tree);
    const old = new Map(folk.map(f => [f.id, f])), sets = [...new Set(agents.filter(a => !a.reads).map(a => a.group))]; folk = agents.map((a, i) => {
      const f = old.get(a.id) ?? { id: a.id, p: null, o: mesh(SQUARE, ballMat(a.id, a.shape, { kind: { value: KIND.agent } })), form: 0, turn: a.reads ? i * 2.4 : 0, round: Math.max(0, sets.indexOf(a.group)) / sets.length * TAU, ring: .95 + .1 * (i % 3), tilt: tiltOf(a.id, .9), plane: tiltOf('agents', .5) };
      Object.assign(f, { name: a.name, goal: a.goal, group: a.group, of: a.of, team: a.team, reads: a.reads, dim: a.dim, at: nodes.has(a.at) ? a.at : null }); if (!f.o.parent) scene.add(f.o); return f; });
    for (const f of folk) { const L = folk.filter(o => o.group === f.group && !o.at); f.many = Math.max(1, L.length); f.nr = Math.max(0, L.indexOf(f)); } for (const [id, f] of old) if (!agents.some(a => a.id === id)) { drop(f.o); }
    return fresh;
  }

  function joined() {
    const L = [], ring = (A, bright) => A.forEach((f, i) => { if (f.p && A.length > 1 && (i || A.length > 2)) L.push([A[(i || A.length) - 1].p, f.p, bright]); }), sets = new Map(); // each to the next, and the last to the first
    for (const f of folk) if (f.reads) { if (!f.dim && f.p) L.push([f.p, root.pos, 1]); } else { const k = f.team || (f.at ? '' : f.group); if (k) sets.set(k, [...(sets.get(k) ?? []), f]); }
    for (const [k, A] of sets) ring(A, k.startsWith('team ') ? 1 : .7); return L;
  }

  // ---- the camera. It follows what is open, also while that moves, or flies freely.
  const goal = { id: null, free: false, d: 60 }, now = { t: new T.Vector3(), off: new T.Vector3(), k: 1, d: 60, d0: 60, az: .5, el: .7, azTo: .5, elTo: .7, hop: 0, stay: 9 }, keys = new Set(); let hot = null, box = null, spot = null, tell = {}, shown = '';
  const fit = n => (n.kids.length ? n.reach * (n.depth ? 2 : 1.8) : 3.1) * (LOOK.phone ? n.kids.length ? 2.5 : 1.6 : 1);
  function visit(id, at_once) {
    const n = nodes.get(id); if (!n) return; goal.id = id; goal.free = false; goal.d = fit(n); now.off.subVectors(now.t, n.pos); now.k = at_once ? 1 : 0; now.stay = 0; now.d0 = now.d; now.hop = Math.min(1.2, now.off.length() / Math.max(goal.d, now.d) * .7); if (!n.kids.length && n.up) { v.subVectors(n.pos, n.up.pos); now.azTo = now.az + turn(now.az, Math.atan2(v.x, v.z) + Math.PI + .95); now.elTo = .22; } else now.elTo = Math.max(now.elTo, .62); if (at_once) now.d = goal.d; card(true);
  }
  const loose = () => { if (!goal.free) { goal.free = true; now.k = 1; } };
  function step(dt, on) {
    const mo = LOOK.mo; time += dt * mo; all.t.value = time; all.on.value = on; all.m.value.set(LOOK.wake.x, LOOK.wake.y, LOOK.W / LOOK.H); const H = LOOK.H, half = Math.tan(cam.fov * Math.PI / 360); all.px.value = H * LOOK.dpr / (2 * half);
    all.win.value.set(LOOK.W * LOOK.dpr, LOOK.H * LOOK.dpr); const run = n => { if (n.up) { n.path.uniforms.here.value = at(n.orbit, n.orbit.M + n.orbit.n * time, n.g.position); n.pos.copy(n.up.pos).add(n.g.position); } n.kids.forEach(run); }; run(root);
    const f = nodes.get(goal.id); now.k = Math.min(1, now.k + dt / (mo ? 1.9 : .01)); if (now.k === 1) now.stay += dt; const s = now.k * now.k * (3 - 2 * now.k); if (!goal.free) now.t.copy(now.off).multiplyScalar(1 - s).add(f.pos);
    if (now.k < 1) now.d = Math.exp(Math.log(now.d0) * (1 - s) + Math.log(goal.d) * s) * (1 + now.hop * Math.sin(s * Math.PI)); else now.d += (goal.d - now.d) * ease(dt, 6);
    now.az += (now.azTo - now.az) * ease(dt, now.k < 1 ? 1.8 : 9); now.el += (now.elTo - now.el) * ease(dt, now.k < 1 ? 1.8 : 9); const c = Math.cos(now.el); w.set(Math.sin(now.az) * c, Math.sin(now.el), Math.cos(now.az) * c);
    if (keys.size) { loose(); const go = (a, b) => (keys.has(a) ? 1 : 0) - (keys.has(b) ? 1 : 0), pace = dt * Math.max(2, now.d * .9); now.t.addScaledVector(w, -go('KeyW', 'KeyS') * pace); v.crossVectors(UP, w).normalize(); now.t.addScaledVector(v, go('KeyD', 'KeyA') * pace); now.t.y += go('KeyE', 'KeyQ') * pace; if (now.t.length() > root.reach * 2.2) now.t.setLength(root.reach * 2.2); }
    cam.position.copy(now.t).addScaledVector(w, now.d); cam.lookAt(now.t); cam.updateMatrixWorld();
    const each = n => {
      const far = Math.max(.1, n.pos.distanceTo(cam.position)), unit = H / (2 * half * far), least = n.kids.length ? n.depth === 1 ? 44 : n.depth === 2 ? 20 : 60 : 6; n.px = n.reach * unit; n.now = Math.max(n.size, Math.min(n.size * 4, least / unit)); n.form = (n.form ?? 0) + ((hot === n.id || n === f && n.up && !goal.free && now.k > .6 && now.stay < 1.6 ? 1 : 0) - (n.form ?? 0)) * ease(dt, 4.5); const u = n.mat.uniforms, plain = n.now * (n.kids.length ? n.up ? .4 : .5 : 1), look = n.up ? n.form : 1; /* the middle always shows the logo */ u.form.value = look; n.rad = u.r.value = plain + (Math.max(plain, 19 / unit) - plain) * n.form; /* room for the symbol */ n.ball.renderOrder = 1e4 - far; if (n.haze) n.haze.uniforms.hot.value = n.warm ?? 0; if (n.path) { const near = goal.free || f.depth === 0 || inside(n, f); n.path.uniforms.hot.value = n.warm ?? 0; n.path.uniforms.calm.value += ((near ? 1 : n === f ? .45 : .1) - n.path.uniforms.calm.value) * ease(dt, 2.5); } /* up close, the lines of other places step back */ n.see = v.subVectors(n.pos, cam.position).dot(cam.getWorldDirection(w)) > .1;
      n.warm = (n.warm ?? 0) + ((hot === n.id ? 1 : 0) - (n.warm ?? 0)) * ease(dt, 8); u.hot.value = n.warm; u.sun.value.copy((n.up ?? n).pos);
      n.moons.forEach((m, i) => { const a = time * (.35 - i * .03) + i * 2.4, r = .72 + i * .05; m.position.set(Math.cos(a) * r, 0, Math.sin(a) * r).applyQuaternion(n.moonTilt ??= tiltOf(n.id + 'moon', .5)); m.material.uniforms.sun.value.copy(n.up.pos); m.renderOrder = 1e4 - w.copy(n.pos).add(m.position).distanceTo(cam.position); }); n.kids.forEach(each);
    }; each(root);
    // Agents that belong together are a small system of their own round the middle. At work each one circles its planet, and a team stays joined. Helpers that read are near the middle.
    folk.forEach(f => {
      const n = nodes.get(f.at) ?? root, work = !!f.at, still = hot === 'agent ' + f.id ? 0 : dt * mo; f.turn += still * (work ? .8 : f.reads ? .5 : .3); f.round += still * .11;
      if (work) v.set(Math.cos(f.turn) * f.ring, 0, Math.sin(f.turn) * f.ring).applyQuaternion(f.tilt).add(n.pos);
      else { const R = root.now * (LOOK.phone ? .8 : 1) * (f.reads ? .95 : 1.9), a = f.reads ? f.turn : f.round, r = f.many > 1 && !f.reads ? Math.max(.95, (f.now ?? 0) * (f.many > 2 ? 1.05 : .9)) : 0; v.set(Math.cos(a) * R, 0, Math.sin(a) * R).applyQuaternion(f.reads ? f.tilt : f.plane).add(root.pos); const b = f.turn + f.nr / f.many * TAU; if (r) { w.set(Math.cos(b) * r, Math.sin(b) * r * .8, 0).applyQuaternion(cam.quaternion); v.add(w); } }
      f.p ??= v.clone(); f.p.lerp(v, f.near = v.distanceTo(f.p) < .3 && !(dt > .2) ? 1 : ease(dt, 2.2)); const h = hot === 'agent ' + f.id; f.form += ((h ? 1 : 0) - f.form) * ease(dt, 3.2); f.o.position.copy(f.p);
      f.now = Math.max(work ? .34 : f.reads ? .5 : .8, (work || f.reads ? 16 : 24) / (H / (2 * half * Math.max(.1, f.p.distanceTo(cam.position))))); const u = f.o.material.uniforms; f.rad = u.r.value = f.now * .5 + Math.max(0, 19 / 24 * (work || f.reads ? 24 : 16) / 16 * f.now * .5 - f.now * .5) * f.form; u.sun.value.copy(n.pos); f.o.renderOrder = 1e4 - f.p.distanceTo(cam.position); u.form.value = f.form; u.hot.value = f.form + (work || f.reads && !f.dim ? .5 : 0); u.dim.value = f.dim ? .5 : 1; });
    { const J = joined(); threads.forEach((l, i) => { l.visible = i < J.length; if (!l.visible) return; const u = l.material.uniforms, [a, b, bright] = J[i]; u.from.value.copy(a); u.to.value.copy(b); u.bright.value = bright; }); }
    labels(on);
  }

  // ---- everything can be pointed at and pressed: an unseen button lies on each thing, and its name shows only while it is pointed at
  const tags = new Map();
  function labels(on) {
    const here = nodes.get(goal.id), wide = LOOK.W, high = LOOK.H, k = high / (2 * Math.tan(cam.fov * Math.PI / 360)), L = [], seen = new Set();
    const place = o => { v.copy(o.pos ?? o.p).project(cam); o.far = Math.max(.1, (o.pos ?? o.p).distanceTo(cam.position)); o.x = (v.x + 1) / 2 * wide; o.y = (1 - v.y) / 2 * high; o.r = o.rad * k / o.far; };
    for (const n of nodes.values()) { place(n); if (goal.free ? n.depth < 2 || n.up.px > high * .3 : n === here || n.up === here || n === here.up || n.up && n.up === here.up) L.push([n.id, n]); }
    for (const f of folk) { place(f); f.see = v.z < 1; if (goal.free || here === root || f.at === here.id) L.push(['agent ' + f.id, f]); }
    const big = [...nodes.values()].filter(n => !n.kids.length && n.r > 26 && n.see);
    for (const [id, n] of L) {
      let b = tags.get(id); if (!b) { b = document.createElement('button'); if (n.pos) b.dataset.star = id; else b.dataset.crew = n.id; tell.put(b, tell.html`<span></span>`); b.onpointerenter = b.onfocus = () => { hot = id; }; b.onpointerleave = b.onblur = () => { if (hot === id) hot = null; }; box.append(b); tags.set(id, b); }
      const name = n.goal ? `${n.name}: ${n.goal}` : n.of ? `${n.name}, one of the ${n.of}` : n.name; if (b._name !== name) { b._name = name; b.firstChild.textContent = name; b.setAttribute('aria-label', name); }
      seen.add(id); const size = Math.round(Math.max(44, Math.min(200, n.r * 2))), ok = on > .5 && n.see && n.x > 0 && n.x < wide && n.y > 60 && n.y < high - 40 && n.r < high * .6 && !big.some(o => o !== n && o.far < n.far && Math.hypot(o.x - n.x, o.y - n.y) < o.r);
      b.style.visibility = ok ? '' : 'hidden'; b.style.width = b.style.height = size + 'px'; b.style.zIndex = 220 - size; b.style.transform = `translate(${(n.x - size / 2).toFixed(1)}px,${(n.y - size / 2).toFixed(1)}px)`;
    }
    for (const [id, b] of tags) if (!seen.has(id)) { b.remove(); tags.delete(id); if (hot === id) hot = null; }
  }
  const inside = (n, f) => !!n.up && (n.up === f || inside(n.up, f));
  const chain = n => n ? [...chain(n.up), n] : [];
  function card(now_) {
    const n = nodes.get(goal.id), { html, put, ic } = tell, who = folk.filter(f => f.at === n.id), key = JSON.stringify([n.id, n.state, n.tasks, who.map(f => f.goal), n.kids.length]); if (key === shown && !now_) return; shown = key; if (!n.up) return put(spot, html``); // the whole universe needs no words
    put(spot, html`<nav class="crumbs">${chain(n.up).map((x, i) => html`<button class="link" data-star="${x.id}">${!i && ic('back')}${i ? x.name : 'Spatium'}</button>`)}</nav><h1>${ic(n.icon)}${n.name}</h1>
${n.means && html`<p class="path">${n.means}</p>`}${n.kids.length ? '' : html`<p class="path">${n.state[0].toUpperCase() + n.state.slice(1)}</p>`}
${who.map(f => html`<p class="w">${f.name}: ${f.goal}</p>`)}${n.tasks.length > 0 && html`<ul>${n.tasks.slice(0, 6).map(x => html`<li>${x}</li>`)}</ul>`}
${n.open && html`<div class="row"><button class="go" data-land="${n.id}">Open it on the dashboard</button></div>`}`);
  }
  return { scene, cam, build, step, visit, get at() { return goal.id; }, get free() { return goal.free; }, get nodes() { return nodes; }, get folk() { return folk; }, get flying() { return now.k < 1 || keys.size > 0; }, now,
    // tools: html, put and ic from the window, so every word is made harmless in one place
    begin(tools) { tell = tools; box = document.getElementById('stars'); spot = document.getElementById('spot'); }, card,
    size() { cam.aspect = LOOK.W / LOOK.H; cam.setViewOffset(LOOK.W, LOOK.H, 0, LOOK.phone ? -20 : 38, LOOK.W, LOOK.H); cam.updateProjectionMatrix(); if (goal.id && !goal.free) goal.d = fit(nodes.get(goal.id)); },
    up() { const n = nodes.get(goal.id); if (goal.free) { visit(n.id); return true; } if (!n.up) return false; visit(n.up.id); return true; },
    turn(dx, dy) { now.azTo -= dx * .005; now.elTo = Math.max(-1.45, Math.min(1.45, now.elTo + dy * .005)); if (now.k < 1) { now.az -= dx * .005; } },
    pan(dx, dy) { loose(); const k = now.d * 2 * Math.tan(cam.fov * Math.PI / 360) / LOOK.H; v.set(1, 0, 0).applyQuaternion(cam.quaternion); now.t.addScaledVector(v, -dx * k); v.set(0, 1, 0).applyQuaternion(cam.quaternion); now.t.addScaledVector(v, dy * k); },
    zoom(k) { goal.d = Math.max(1.3, Math.min(fit(root) * 1.6, goal.d * k)); if (now.k < 1) { now.k = 1; now.d0 = now.d; if (!goal.free) { goal.free = true; } } },
    key(code, on) { if (!['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE'].includes(code)) return false; on ? keys.add(code) : keys.delete(code); return true; }, still() { keys.clear(); },
    // the closest thing under the pointer, with some room around small ones
    pick(x, y) { let best = null, d = 1e9; for (const n of nodes.values()) if (n.see && n.x !== undefined && tags.has(n.id)) { const q = Math.hypot(n.x - x, n.y - y) - Math.max(18, n.r); if (q < 0 && q < d) { d = q; best = n.id; } } return best; }
  };
})();
