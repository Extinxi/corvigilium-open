// The Spatium view: everything you have as a universe you can fly around in. Loaded the first time it is opened, and only drawn while it is open.
// A subject is a galaxy, a group is a smaller system inside it, a project is a planet, each thing to do is a moon, and each agent is a small cloud, close to the others in its group.
// Everything is loose dots without names. Point at something and its dots gather into its symbol, with the name under it. A moving pointer brushes the dots along, and they drift back. Nothing is made bigger by pointing at it.
// Corvigilium is the centre. Names, order and symbols come from the project list, so nothing here is made up; only the dust and the far stars are decoration.
const Uni = (() => {
  const scene = new T.Scene(), cam = new T.PerspectiveCamera(42, 1, .05, 1500), all = { t: { value: 0 }, px: { value: 1 }, on: { value: 0 }, m: { value: new T.Vector3(9, 9, 1) }, push: { value: LOOK.push } }, UP = new T.Vector3(0, 1, 0), v = new T.Vector3(), w = new T.Vector3(), BLACK = new T.MeshBasicMaterial({ color: '#050506' });
  scene.background = new T.Color('#050506');
  const PLANET = .5, STEP = .8, hash = s => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return (h >>> 0) % 2147483646 + 1; };
  const mat = (vertexShader, own = {}) => new T.ShaderMaterial({ uniforms: { ...all, ...own }, transparent: true, depthWrite: false, vertexShader: 'uniform float t,px,on;uniform vec3 m;uniform vec2 push;varying float b;\n' + vertexShader.replace('void main()', 'void body()') + '\nvoid main(){body();vec2 q=gl_Position.xy/gl_Position.w-m.xy;q.x*=m.z;float k=fract(sin(dot(position,vec3(12.9,78.2,37.7)))*437.5),f=exp(-dot(q,q)*45.);float a=fract(k*17.)*6.283,j=fract(k*53.);vec2 d=(push*(.15+.85*k*k)+length(push)*vec2(cos(a),sin(a))*j*j*.7)*f*.12;gl_Position.xy+=vec2(d.x/m.z,d.y)*gl_Position.w;}', fragmentShader: 'varying float b;void main(){float a=smoothstep(.5,.3,length(gl_PointCoord-.5));if(a<.02||b<.01)discard;gl_FragColor=vec4(vec3(1.),a*min(1.,b));}' });
  const geo = o => { const G = new T.BufferGeometry(); for (const [k, [a, n]] of Object.entries(o)) G.setAttribute(k, new T.BufferAttribute(a, n)); return G; };
  const points = (G, m, order = 1) => { const p = new T.Points(G, m); p.frustumCulled = false; p.renderOrder = order; return p; };

  // ---- a planet: a ball of dots with a day side, turned towards the middle it circles. A black ball inside hides what is behind it.
  const ball = n => { const p = new Float32Array(n * 3), R = seeded(17); for (let i = 0; i < n; i++) { const y = Math.max(-1, Math.min(1, 1 - 2 * (i + R() * 1.6) / n)), r = Math.sqrt(1 - y * y), a = i * 2.39996 + (R() - .5) * 5 / Math.sqrt(n); p.set([Math.cos(a) * r, y, Math.sin(a) * r], i * 3); } return geo({ position: [p, 3] }); }, BALL = ball(5200), SMALL = ball(420), CORE = new T.SphereGeometry(.97, 24, 16);
  const ballMat = (id, own) => mat(`attribute vec3 to;uniform vec3 sun;uniform float seed,dim,hot,form;
float land(vec3 p){return sin(p.x*3.1+seed)*sin(p.y*4.3+seed*1.7)+.6*sin(p.z*6.7+seed*2.3+p.x*2.)+.35*sin(p.y*13.+p.x*9.+seed);}
void main(){float h=land(position),c=cos(t*.12),s=sin(t*.12);vec3 n=vec3(position.x*c+position.z*s,position.y,position.z*c-position.x*s);vec4 W=modelMatrix*vec4(n*(1.+.035*max(0.,h)),1.);vec3 N=normalize(mat3(modelMatrix)*n),L=normalize(sun-W.xyz);
float day=smoothstep(-.15,.75,dot(N,L));float rim=pow(1.-max(0.,dot(N,normalize(cameraPosition-W.xyz))),3.);b=(.05+day*(.16+.84*smoothstep(-.5,.7,h))+rim*.16+hot*.25)*dim*on;vec4 e=viewMatrix*W;float z=length(modelMatrix[0].xyz);if(form>.001){float q=fract(sin(dot(position,vec3(12.9,78.2,37.7)))*437.5),u=clamp(form*1.5-q*.5,0.,1.);u=u*u*(3.-2.*u);vec4 o=viewMatrix*vec4(modelMatrix[3].xyz,1.);float g=.28*sin(t*.9);vec3 k=to;k.xz=mat2(cos(g),-sin(g),sin(g),cos(g))*k.xz;e.xyz=mix(e.xyz,o.xyz+k*z*2.1,u)+normalize(e.xyz-o.xyz+.0001)*z*.5*sin(u*3.1416)*q;b=mix(b,(.5+.45*q)*max(dim,.7)*on,u);}gl_Position=projectionMatrix*e;gl_PointSize=clamp(.034*z*px/-e.z,1.3,7.);}`, { form: { value: 0 }, sun: { value: new T.Vector3() }, seed: { value: hash(id) % 628 / 100 }, dim: { value: 1 }, hot: { value: 0 }, ...own });
  const planet = (S, id) => { const p = BALL.attributes.position.array, n = p.length / 3, a = new Float32Array(n * 3), R = seeded(hash(id)); for (let i = 0; i < n; i++) { const s = S[R() * S.length | 0]; a.set([s[0] + (R() - .5) * .012, s[1] + (R() - .5) * .012, (R() - .5) * .12], i * 3); } return geo({ position: [p.slice(), 3], to: [a, 3] }); };
  // ---- the core of a galaxy or a system, and an agent: a turning cloud of dots that gathers into its symbol. It always faces you.
  const signGeo = (S, id, n) => { const p = new Float32Array(n * 3), q = new Float32Array(n), l = new Float32Array(n * 3), R = seeded(hash(id)); for (let i = 0; i < n; i++) { const a = S[R() * S.length | 0], h = R() * 2 - 1, c = R() * TAU, d = .46 * R() ** 1.5, k = Math.sqrt(1 - h * h) * d; l.set([Math.cos(c) * k, h * d * .8, Math.sin(c) * k], i * 3); p.set([a[0] + (R() - .5) * .012, a[1] + (R() - .5) * .012, (R() - .5) * .16], i * 3); q[i] = R(); } return geo({ position: [p, 3], loose: [l, 3], q: [q, 1] }); };
  const signMat = () => mat(`attribute vec3 loose;attribute float q;uniform float hot,dim,form;void main(){float u=clamp(form*1.5-q*.5,0.,1.);u=u*u*(3.-2.*u);float g=t*(.1+.05/(.12+length(loose)));vec3 l=loose;l.xz=mat2(cos(g),-sin(g),sin(g),cos(g))*l.xz;l*=1.+.06*sin(t*.8+q*30.);vec3 p=mix(l,position,u)+vec3(sin(q*40.),cos(q*70.),sin(q*55.))*sin(u*3.1416)*.16+vec3(sin(t*.7+q*40.),cos(t*.6+q*50.),sin(t*.5+q*60.))*.006;if(q>.93)p*=1.+.5*fract(q*91.+t*.1);b=(q>.93?.5*(1.-fract(q*91.+t*.1)):mix(.26+.5*q,.55+.45*q,u)+hot*.3)*dim*on;vec4 e=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*e;gl_PointSize=clamp((.02+.012*q)*length(modelMatrix[0].xyz)*px/-e.z,1.3,7.);}`, { hot: { value: 0 }, dim: { value: 1 }, form: { value: 0 } });
  // ---- the dust of a galaxy, two arms that turn faster near the middle
  const dust = (id, R) => { const n = Math.min(9000, 2200 + R * 330 | 0), p = new Float32Array(n * 3), q = new Float32Array(n), F = seeded(hash(id) + 7); for (let i = 0; i < n; i++) { const r = R * (.12 + .95 * F() ** .75), arm = (i % 2) * Math.PI + Math.log(r / R + .1) * 2.6 + (F() - .5) * 1.5 * (.4 + F()); p.set([arm, r, (F() + F() - 1) * R * .045], i * 3); q[i] = F(); } return geo({ position: [p, 3], q: [q, 1] }); };
  const dustMat = R => mat(`attribute float q;uniform float R,hot;void main(){float r=position.y,a=position.x-t*.012/(.25+r/R);r+=hot*sin(r*2.4-t*3.)*.16;vec4 e=modelViewMatrix*vec4(cos(a)*r,position.z,sin(a)*r,1.);b=(.16+.6*q*q)*(1.25-r/R)*(1.+hot*(.7+.5*sin(r*2.4-t*3.)))*on*smoothstep(.4,3.,-e.z);gl_Position=projectionMatrix*e;gl_PointSize=clamp((.04+.07*q)*px/-e.z,1.25,4.);}`, { R: { value: R }, hot: { value: 0 } });
  const lineMat = mat('attribute float q;uniform float near;void main(){vec4 e=modelViewMatrix*vec4(position,1.);b=.34*on*smoothstep(150.,15.,-e.z);gl_Position=projectionMatrix*e;gl_PointSize=clamp(.03*px/-e.z,1.,2.2);}');
  (() => { const n = 2600, p = new Float32Array(n * 3), q = new Float32Array(n), R = seeded(3); for (let i = 0; i < n; i++) { const y = R() * 2 - 1, a = R() * TAU, k = Math.sqrt(1 - y * y); p.set([Math.cos(a) * k * 900, y * 900, Math.sin(a) * k * 900], i * 3); q[i] = R(); } const s = points(geo({ position: [p, 3], q: [q, 1] }), mat('attribute float q;void main(){b=(.2+.75*q*q*q)*on*(.85+.15*sin(t*.6+q*90.));gl_Position=projectionMatrix*vec4(mat3(viewMatrix)*position,1.);gl_PointSize=1.+1.6*q*q;}'), 0); scene.add(s); })();

  // ---- the system: who circles whom, and how far out. Each orbit is an ellipse with the middle in one focal point, in its own plane.
  let root = null, nodes = new Map(), key = '', folk = [], time = 0; const world = new T.Group(); scene.add(world);
  const tiltOf = (id, much) => { const h = hash(id); return new T.Quaternion().setFromEuler(new T.Euler(((h % 97) / 97 - .5) * 2 * much, (h % 89) / 89 * TAU, ((h % 83) / 83 - .5) * 2 * much)); };
  const at = (o, M, out) => { let E = M; for (let i = 0; i < 5; i++) E -= (E - o.e * Math.sin(E) - M) / (1 - o.e * Math.cos(E)); return out.set((Math.cos(E) - o.e) * o.a, 0, Math.sin(E) * o.a * Math.sqrt(1 - o.e * o.e)).applyQuaternion(o.q); };
  function lay(n, depth) {
    n.kids.forEach(k => lay(k, depth + 1)); n.depth = depth;
    n.size = !n.kids.length ? PLANET : depth === 0 ? 4.6 : depth === 1 ? 1.9 : 1.15; let edge = n.kids.length ? n.size * .75 : 0;
    if (depth === 0) { // the galaxies share one pace and one distance, so they never meet, however many there are
      const out = n.kids.filter(k => k.kids.length), near = n.kids.filter(k => !k.kids.length), least = Math.max(...out.map(k => k.reach), 0) * .7; out.forEach(k => { const f = least / k.reach; if (f > 1) { k.kids.forEach(c => c.orbit.a *= f); k.reach = least; } }); /* a subject with few projects is still a proper galaxy */ near.forEach(k => edge = ring(k, edge, .3)); const big = Math.max(...out.map(k => k.reach), 4), D = Math.max(edge + big + 3, big / Math.sin(Math.PI / Math.max(3, out.length)) * 1.12);
      out.forEach((k, i) => k.orbit = { a: D, e: .04, q: tiltOf('space', .12).multiply(new T.Quaternion().setFromEuler(new T.Euler(((i % 3) - 1) * .2, 0, ((i % 2) - .5) * .22))), M: i / out.length * TAU, n: .004 }); n.reach = D + big;
    } else { n.kids.forEach(k => edge = ring(k, edge, depth === 1 ? .22 : .4)); n.reach = n.kids.length ? edge : STEP; }
  }
  const ring = (k, edge, much) => { const h = hash(k.id), e = .03 + (h % 71) / 71 * .07, a = (edge + .12 + k.reach) / (1 - e); k.orbit = { a, e, q: tiltOf(k.id, much), M: (h % 61) / 61 * TAU, n: .55 / a ** 1.5 }; return a * (1 + e) + k.reach; };
  const drop = o => { o.traverse(x => { if (x.geometry && ![BALL, SMALL, CORE].includes(x.geometry)) x.geometry.dispose(); if (x.material && x.material !== BLACK && x.material !== lineMat) x.material.dispose(); }); o.removeFromParent(); };
  // tree: { id, name, means, icon, shape, kids, state, tasks, open }
  function build(tree, agents) {
    const sketch = n => [n.id, n.name, n.icon, n.kids.map(sketch)], k = JSON.stringify(sketch(tree)), fresh = k !== key;
    if (fresh) {
      key = k; [...world.children].forEach(drop); nodes = new Map(); root = tree; lay(root, 0);
      const make = (n, up) => {
        const g = n.g = new T.Group(); n.up = up; nodes.set(n.id, n); (up ? up.g : world).add(g); n.pos = new T.Vector3(); n.body = new T.Group(); g.add(n.body); n.moons = [];
        if (n.kids.length) { n.sign = points(signGeo(n.shape, n.id, n.depth ? 1500 : 5200), signMat(), 3); n.body.add(n.sign); n.mat = n.sign.material; if (n.depth === 1) { const d = points(dust(n.id, n.reach), dustMat(n.reach), 0); d.quaternion.copy(tiltOf(n.id, .22)); g.add(d); n.dust = d.material; } }
        else { n.mat = ballMat(n.id); n.core = new T.Mesh(CORE, BLACK); n.body.add(n.core, points(planet(n.shape, n.id), n.mat, 2)); }
        const N = 150, L = new Float32Array(n.kids.length * N * 3); n.kids.forEach((c, j) => { for (let i = 0; i < N; i++) at(c.orbit, i / N * TAU, v).toArray(L, (j * N + i) * 3); make(c, n); }); if (n.kids.length) g.add(points(geo({ position: [L, 3] }), lineMat, 0));
      }; make(root, null); if (!nodes.has(goal.id)) goal.id = root.id;
    }
    // what changes often: the moons, what is paused, and who is at work
    const live = n => { const m = nodes.get(n.id); m.state = n.state; m.tasks = n.tasks ?? []; m.open = n.open; m.means = n.means; if (!m.kids.length) m.mat.uniforms.dim.value = m.state === 'active' ? 1 : .42; const want = Math.min(6, m.tasks.length); while (m.moons.length > want) m.moons.pop().removeFromParent(); while (m.moons.length < want) { const b = new T.Group(); b.add(new T.Mesh(CORE, BLACK), points(SMALL, ballMat(m.id + m.moons.length), 2)); b.scale.setScalar(.085); m.g.add(b); m.moons.push(b); } n.kids.forEach(live); }; live(tree);
    const old = new Map(folk.map(f => [f.id, f])), sets = [...new Set(agents.filter(a => !a.reads).map(a => a.group))]; folk = agents.map((a, i) => {
      const f = old.get(a.id) ?? { id: a.id, p: null, o: points(signGeo(a.shape, a.id, 420), signMat(), 4), form: 0, turn: a.reads ? i * 2.4 : 0, round: Math.max(0, sets.indexOf(a.group)) / sets.length * TAU, ring: .95 + .1 * (i % 3), tilt: tiltOf(a.id, .9), plane: tiltOf('agents', .5) };
      Object.assign(f, { name: a.name, goal: a.goal, group: a.group, of: a.of, team: a.team, reads: a.reads, dim: a.dim, at: nodes.has(a.at) ? a.at : null }); if (!f.o.parent) scene.add(f.o); return f; });
    for (const f of folk) { const L = folk.filter(o => o.group === f.group && !o.at); f.many = Math.max(1, L.length); f.nr = Math.max(0, L.indexOf(f)); } for (const [id, f] of old) if (!agents.some(a => a.id === id)) { drop(f.o); }
    return fresh;
  }

  // ---- threads of dots that run between agents that belong together
  const PER = 56, thread = points(geo({ position: [new Float32Array(PER * 24 * 3), 3], q: [new Float32Array(PER * 24), 1] }), mat('attribute float q;void main(){vec4 e=viewMatrix*vec4(position,1.);b=q*on;gl_Position=projectionMatrix*e;gl_PointSize=clamp(.07*px/-e.z,1.9,3.4);}'), 3); scene.add(thread);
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
    const run = n => { if (n.up) { at(n.orbit, n.orbit.M + n.orbit.n * time, n.g.position); n.pos.copy(n.up.pos).add(n.g.position); } n.kids.forEach(run); }; run(root);
    const f = nodes.get(goal.id); now.k = Math.min(1, now.k + dt / (mo ? 1.9 : .01)); if (now.k === 1) now.stay += dt; const s = now.k * now.k * (3 - 2 * now.k); if (!goal.free) now.t.copy(now.off).multiplyScalar(1 - s).add(f.pos);
    if (now.k < 1) now.d = Math.exp(Math.log(now.d0) * (1 - s) + Math.log(goal.d) * s) * (1 + now.hop * Math.sin(s * Math.PI)); else now.d += (goal.d - now.d) * ease(dt, 6);
    now.az += (now.azTo - now.az) * ease(dt, now.k < 1 ? 1.8 : 9); now.el += (now.elTo - now.el) * ease(dt, now.k < 1 ? 1.8 : 9); const c = Math.cos(now.el); w.set(Math.sin(now.az) * c, Math.sin(now.el), Math.cos(now.az) * c);
    if (keys.size) { loose(); const go = (a, b) => (keys.has(a) ? 1 : 0) - (keys.has(b) ? 1 : 0), pace = dt * Math.max(2, now.d * .9); now.t.addScaledVector(w, -go('KeyW', 'KeyS') * pace); v.crossVectors(UP, w).normalize(); now.t.addScaledVector(v, go('KeyD', 'KeyA') * pace); now.t.y += go('KeyE', 'KeyQ') * pace; if (now.t.length() > root.reach * 2.2) now.t.setLength(root.reach * 2.2); }
    cam.position.copy(now.t).addScaledVector(w, now.d); cam.lookAt(now.t); cam.updateMatrixWorld();
    const each = n => {
      const far = Math.max(.1, n.pos.distanceTo(cam.position)), unit = H / (2 * half * far), least = n.kids.length ? n.depth === 1 ? 44 : n.depth === 2 ? 20 : 60 : 4; n.px = n.reach * unit; n.now = Math.max(n.size, Math.min(n.size * 4, least / unit)); n.form = (n.form ?? 0) + ((hot === n.id || n === f && n.up && !goal.free && now.k > .6 && now.stay < 1.6 ? 1 : 0) - (n.form ?? 0)) * ease(dt, 3.2); n.mat.uniforms.form.value = n.form; n.body.scale.setScalar(n.now); if (n.core) n.core.scale.setScalar(Math.max(.001, 1 - n.form * 2.5)); if (n.dust) n.dust.uniforms.hot.value = n.warm ?? 0; n.see = v.subVectors(n.pos, cam.position).dot(cam.getWorldDirection(w)) > .1;
      n.warm = (n.warm ?? 0) + ((hot === n.id ? 1 : 0) - (n.warm ?? 0)) * ease(dt, 8); n.mat.uniforms.hot.value = n.warm; if (n.sign) { n.sign.quaternion.copy(cam.quaternion); n.sign.rotateY(Math.sin(time * .3 + n.depth) * .3); } else n.mat.uniforms.sun.value.copy(n.up.pos);
      n.moons.forEach((m, i) => { const a = time * (.35 - i * .03) + i * 2.4, r = .72 + i * .05; m.position.set(Math.cos(a) * r, 0, Math.sin(a) * r).applyQuaternion(n.moonTilt ??= tiltOf(n.id + 'moon', .5)); const u = m.children[1].material.uniforms; u.sun.value.copy(n.up.pos); }); n.kids.forEach(each);
    }; each(root);
    // Agents that belong together are a small system of their own round the middle. At work each one circles its planet, and a team stays joined. Helpers that read are near the middle.
    folk.forEach(f => {
      const n = nodes.get(f.at) ?? root, work = !!f.at, still = hot === 'agent ' + f.id ? 0 : dt * mo; f.turn += still * (work ? .8 : f.reads ? .5 : .3); f.round += still * .11;
      if (work) v.set(Math.cos(f.turn) * f.ring, 0, Math.sin(f.turn) * f.ring).applyQuaternion(f.tilt).add(n.pos);
      else { const R = root.now * (LOOK.phone ? .8 : 1) * (f.reads ? .95 : 1.9), a = f.reads ? f.turn : f.round, r = f.many > 1 && !f.reads ? Math.max(.95, (f.now ?? 0) * (f.many > 2 ? 1.05 : .9)) : 0; v.set(Math.cos(a) * R, 0, Math.sin(a) * R).applyQuaternion(f.reads ? f.tilt : f.plane).add(root.pos); const b = f.turn + f.nr / f.many * TAU; if (r) { w.set(Math.cos(b) * r, Math.sin(b) * r * .8, 0).applyQuaternion(cam.quaternion); v.add(w); } }
      f.p ??= v.clone(); f.p.lerp(v, f.near = v.distanceTo(f.p) < .3 && !(dt > .2) ? 1 : ease(dt, 2.2)); const h = hot === 'agent ' + f.id; f.form += ((h ? 1 : 0) - f.form) * ease(dt, 3.2); f.o.position.copy(f.p); f.o.quaternion.copy(cam.quaternion);
      f.now = Math.max(work ? .34 : f.reads ? .5 : .8, (work || f.reads ? 16 : 24) / (H / (2 * half * Math.max(.1, f.p.distanceTo(cam.position))))); f.o.scale.setScalar(f.now); const u = f.o.material.uniforms; u.form.value = f.form; u.hot.value = f.form + (work || f.reads && !f.dim ? .5 : 0); u.dim.value = f.dim ? .5 : 1; });
    { const p = thread.geometry.attributes.position, q = thread.geometry.attributes.q; let i = 0; for (const [a, b, bright] of joined()) for (let k = 0, N = Math.max(5, Math.min(PER, a.distanceTo(b) * H / (2 * half * Math.max(.1, a.distanceTo(cam.position))) / 7 | 0)); k < N && i < p.count; k++, i++) { const u = (k / N + time * .06) % 1, z = Math.sin(u * Math.PI); v.lerpVectors(a, b, u); v.y += z * .12; p.setXYZ(i, v.x, v.y, v.z); q.setX(i, z * bright); } thread.geometry.setDrawRange(0, i); p.needsUpdate = q.needsUpdate = true; }
    labels(on);
  }

  // ---- everything can be pointed at and pressed: an unseen button lies on each thing, and its name shows only while it is pointed at
  const tags = new Map();
  function labels(on) {
    const here = nodes.get(goal.id), wide = LOOK.W, high = LOOK.H, k = high / (2 * Math.tan(cam.fov * Math.PI / 360)), L = [], seen = new Set();
    const place = o => { v.copy(o.pos ?? o.p).project(cam); o.far = Math.max(.1, (o.pos ?? o.p).distanceTo(cam.position)); o.x = (v.x + 1) / 2 * wide; o.y = (1 - v.y) / 2 * high; o.r = o.now * k / o.far * (o.core ? 1 : .5); };
    for (const n of nodes.values()) { place(n); if (goal.free ? n.depth < 2 || n.up.px > high * .3 : n === here || n.up === here || n === here.up || n.up && n.up === here.up) L.push([n.id, n]); }
    for (const f of folk) { place(f); f.see = v.z < 1; if (goal.free || here === root || f.at === here.id) L.push(['agent ' + f.id, f]); }
    const big = [...nodes.values()].filter(n => n.core && n.r > 26 && n.see);
    for (const [id, n] of L) {
      let b = tags.get(id); if (!b) { b = document.createElement('button'); if (n.pos) b.dataset.star = id; else b.dataset.crew = n.id; tell.put(b, tell.html`<span></span>`); b.onpointerenter = b.onfocus = () => { hot = id; }; b.onpointerleave = b.onblur = () => { if (hot === id) hot = null; }; box.append(b); tags.set(id, b); }
      const name = n.goal ? `${n.name}: ${n.goal}` : n.of ? `${n.name}, one of the ${n.of}` : n.name; if (b._name !== name) { b._name = name; b.firstChild.textContent = name; b.setAttribute('aria-label', name); }
      seen.add(id); const size = Math.round(Math.max(44, Math.min(200, n.r * 2))), ok = on > .5 && n.see && n.x > 0 && n.x < wide && n.y > 60 && n.y < high - 40 && n.r < high * .6 && !big.some(o => o !== n && o.far < n.far && Math.hypot(o.x - n.x, o.y - n.y) < o.r);
      b.style.visibility = ok ? '' : 'hidden'; b.style.width = b.style.height = size + 'px'; b.style.zIndex = 220 - size; b.style.transform = `translate(${(n.x - size / 2).toFixed(1)}px,${(n.y - size / 2).toFixed(1)}px)`;
    }
    for (const [id, b] of tags) if (!seen.has(id)) { b.remove(); tags.delete(id); if (hot === id) hot = null; }
  }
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
