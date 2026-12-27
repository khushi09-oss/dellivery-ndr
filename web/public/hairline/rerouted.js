/**
 * Rerouted: a parcel waiting on the first of three stepping pads, the days it
 * could try again. The pad under the pointer takes the parcel: it hops across
 * on the 700ms lift curve and the pads sink under it, staggered outwards from
 * the one chosen. The parcel's tape and flap seam say what it is; the pads are
 * numbered with dots on their lids. The slider is the hop's height.
 */
const {
  Cam, clamp, facing, fit, lerp, prism, proj, rings, seg, unproj,
  tdone, tset, tval, tween, flatDot, mk, place, pointer, put, register, disposer, solid,
} = HL;

const PAD = 34, PH = 5, SINK = 1.6, STEP = 45;
const PADS = [[0, 0], [48, 12], [96, 0]];
const B = 28, BD = 24, BH = 22, TAPE = 3.2;
const NAMES = ["today", "+1 day", "+2 days"];

function mount({ stage, svg, read }, value) {
  const bag = disposer();
  let hop = value;

  const C = Cam(45, 0.5, 2.3);
  const lo = [-PAD / 2, -PAD / 2], hiC = [PADS[2][0] + PAD / 2, PADS[1][1] + PAD / 2];
  fit(C, [[lo[0], lo[1], 0], [hiC[0], hiC[1], 0], [hiC[0], lo[1], 0], [lo[0], hiC[1], 0], [48, 12, PH + BH + 24]], 200, 166);
  const P = proj(C), front = facing(C);

  const g = mk("g", {}, svg);
  const pads = PADS.map(([cx, cy], i) => {
    const [ring, inner] = rings(cx - PAD / 2, cy - PAD / 2, cx + PAD / 2, cy + PAD / 2, 7, 1.6);
    const el = solid(g);
    const dots = [];
    for (let k = 0; k <= i; k++) dots.push(flatDot(el.g, C, 0.9, "dot off"));
    return { cx, cy, ring, inner, el, dots, z: tween(0), drawn: NaN };
  });

  // The parcel: a rounded box, its flap seam along x and a band of tape across it.
  const parcel = solid(g);
  const seam = mk("path", { class: "nf lo" }, parcel.g), tape = mk("path", { class: "nf lo" }, parcel.g);
  const [pRing, pInner] = rings(-B / 2, -BD / 2, B / 2, BD / 2, 3, 1.3);
  const pos = tween(0);
  let drawnPos = NaN, drawnZ = NaN, after = -1;

  function drawPad(p) {
    const s = tval(p.z, performance.now()), top = PH - s;
    if (top === p.drawn) return;
    p.drawn = top;
    put(p.el, prism(P, front, p.ring, p.inner, 0, top));
    p.dots.forEach((el, k) => place(el, P(p.cx - p.dots.length * 1.6 + 1.6 + k * 3.2, p.cy + PAD / 2 - 5, top)));
  }

  function drawParcel(f) {
    const i0 = clamp(Math.floor(f), 0, PADS.length - 2), t = f - i0;
    const x = lerp(PADS[i0][0], PADS[i0 + 1][0], t), y = lerp(PADS[i0][1], PADS[i0 + 1][1], t);
    const near = Math.round(f), base = Number.isNaN(pads[near].drawn) ? PH : pads[near].drawn;
    const z0 = base + hop * Math.sin(Math.PI * (t > 0.999 ? 0 : t));
    if (f === drawnPos && z0 === drawnZ) return;
    drawnPos = f; drawnZ = z0;
    // paint the parcel just after the pad it is over, so nearer pads still cover it
    if (after !== near) { after = near; pads[near].el.g.after(parcel.g); }
    const ring = pRing.map((q) => ({ ...q, u: q.u + x, v: q.v + y })), inner = pInner.map((q) => ({ ...q, u: q.u + x, v: q.v + y }));
    put(parcel, prism(P, front, ring, inner, z0, z0 + BH));
    const zt = z0 + BH;
    seam.setAttribute("d", seg(P(x - B / 2 + 2, y, zt), P(x + B / 2 - 2, y, zt)));
    tape.setAttribute("d", [-TAPE, TAPE].map((d) =>
      seg(P(x + d, y - BD / 2 + 1.5, zt), P(x + d, y + BD / 2, zt)) + seg(P(x + d, y + BD / 2, zt), P(x + d, y + BD / 2, z0 + 4))).join(""));
  }

  const L = register(stage, (_dt, now) => {
    let m = false;
    pads.forEach((p) => { drawPad(p); if (!tdone(p.z, now)) m = true; });
    drawParcel(tval(pos, now));
    if (!tdone(pos, now)) m = true;
    return m;
  });
  bag.add(L.unregister);

  let act = -2;
  function setActive(a) {
    if (a === act) return;
    act = a;
    const now = performance.now(), to = a < 0 ? 0 : a;
    tset(pos, to, now, 0);
    pads.forEach((p, i) => {
      tset(p.z, a < 0 ? 0 : i === a ? SINK : 0, now, Math.abs(i - to) * STEP);
      p.el.sil.classList.toggle("hi", i === a);
      p.dots.forEach((d) => d.setAttribute("class", i === a ? "dot" : "dot off"));
    });
    parcel.sil.classList.toggle("hi", a < 0);
    read.textContent = a < 0 ? "rest" : NAMES[a];
    L.wake();
  }

  // hit: the pointer on the pads' resting lids, which never move; the nearest pad within reach
  function hit([sx, sy]) {
    const [x, y] = unproj(C, sx, sy, PH);
    let best = -1, bd = PAD * 0.75;
    PADS.forEach(([cx, cy], i) => { const d = Math.hypot(x - cx, y - cy); if (d < bd) { bd = d; best = i; } });
    return best;
  }

  setActive(-1);
  bag.add(pointer(stage, { move: (p) => setActive(hit(p)), leave: () => setActive(-1) }));
  bag.add(() => svg.replaceChildren());

  return { set: (v) => { hop = v; drawnZ = NaN; L.wake(); }, destroy: bag.dispose };
}

hairline({
  name: "rerouted",
  means: "A parcel waits on the first of three stepping pads; point at a day and it hops there.",
  rules: [1, 2, 5, 8],
  range: [4, 14, 24],
  tour: [[190, 173], [288, 203], null],
  mount,
});
