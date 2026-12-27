/**
 * Rack: a parcel rack, a back and a side panel holding three bare shelves,
 * the desk with nothing waiting. The shelf under the pointer slides out to
 * show it holds nothing; its neighbours follow a little, staggered outwards
 * from it. At rest the middle shelf is left half out, where the last parcel
 * was taken. Each shelf is tested on its own resting top. The slider is how
 * far the chosen shelf slides.
 */
const {
  Cam, facing, fit, prism, proj, rings, unproj,
  tdone, tset, tval, tween, flatDot, mk, place, pointer, put, register, disposer, solid,
} = HL;

const W = 72, D = 30, T = 4, HT = 70, ST = 3, STEP = 45;
const TOPS = [8, 34, 60];            // bottom to top
const REST = [2, 8, 0];              // a composed rest: the middle shelf left half out
const NAME = (k) => `shelf ${TOPS.length - k} · 0`;

function mount({ stage, svg, read }, value) {
  const bag = disposer();
  let OUT = value;

  const C = Cam(45, 0.5, 2.45);
  fit(C, [[-T, -T, 0], [W, D + 18, 0], [W, -T, HT], [-T, D + 18, HT], [W, D + 18, TOPS[2]]], 200, 166);
  const P = proj(C), front = facing(C);
  const g = mk("g", {}, svg);

  const box = (x0, y0, x1, y1, z0, z1, r = 2.4, b = 1.1) => { const [ring, inner] = rings(x0, y0, x1, y1, r, b); return prism(P, front, ring, inner, z0, z1); };
  put(solid(g), box(0, -T, W, 0, 0, HT));
  put(solid(g), box(-T, -T, 0, D, 0, HT));

  const shelves = TOPS.map((top, k) => {
    const el = solid(g);
    // two fixing pegs where the shelf meets the side panel, dim
    const pegs = [flatDot(g, C, 0.7, "dot off"), flatDot(g, C, 0.7, "dot off")];
    return { top, el, pegs, out: tween(REST[k]), drawn: NaN };
  });

  function draw(s, now) {
    const o = tval(s.out, now);
    if (o === s.drawn) return;
    s.drawn = o;
    put(s.el, box(0, o, W, D + o, s.top - ST, s.top, 2.2, 1));
    place(s.pegs[0], P(1.5, D * 0.25, s.top + 0.3));
    place(s.pegs[1], P(1.5, D * 0.75, s.top + 0.3));
  }

  const L = register(stage, (_dt, now) => {
    let m = false;
    shelves.forEach((s) => { draw(s, now); if (!tdone(s.out, now)) m = true; });
    return m;
  });
  bag.add(L.unregister);

  let act = -2;
  function setActive(a) {
    if (a === act) return;
    const now = performance.now(), from = a >= 0 ? a : Math.max(act, 0);
    act = a;
    shelves.forEach((s, k) => {
      const to = a < 0 ? REST[k] : k === a ? OUT : Math.abs(k - a) === 1 ? OUT * 0.3 : 0;
      tset(s.out, to, now, Math.abs(k - from) * STEP);
      s.el.sil.classList.toggle("hi", a < 0 ? k === 1 : k === a);
    });
    read.textContent = a < 0 ? "rest" : NAME(a);
    L.wake();
  }

  // hit: each shelf on its own resting top; the one that puts the pointer nearest its middle
  function hit([sx, sy]) {
    let best = -1, bd = Infinity;
    shelves.forEach((s, k) => {
      const [x, y] = unproj(C, sx, sy, s.top);
      const dy = y - (REST[k] + D / 2), dx = x - W / 2;
      if (Math.abs(dx) > W / 2 + 4 || Math.abs(dy) > D / 2 + 10) return;
      const d = Math.hypot(dx / W, dy / D);
      if (d < bd) { bd = d; best = k; }
    });
    return best;
  }

  setActive(-1);
  bag.add(pointer(stage, { move: (p) => setActive(hit(p)), leave: () => setActive(-1) }));
  bag.add(() => svg.replaceChildren());

  return { set: (v) => { OUT = v; const a = act; act = -2; setActive(a); }, destroy: bag.dispose };
}

hairline({
  name: "rack",
  means: "A parcel rack with three bare shelves: point at one and it slides out, holding nothing.",
  rules: [1, 2, 5, 9],
  range: [6, 12, 18],
  tour: [[212, 88], [202, 148], null],
  mount,
});
