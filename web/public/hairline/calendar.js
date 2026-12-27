/**
 * Calendar: a flip calendar on an A-frame stand, four day pages from today to
 * three days on. At rest it stands open on the booked day, two pages already
 * thrown over the bar. Point along its width to pick a day: the pages before
 * it flip over the binding and the ones after fall back, staggered outwards
 * from the day picked. Each page counts its day in dots. The slider is the
 * stagger, in ms.
 */
const {
  Cam, clamp, fillet, fit, poly, proj, prism, rings, facing, seg, unproj,
  tdone, tset, tval, tween, mk, place, pointer, put, register, disposer, solid,
} = HL;

const N = 4, W = 70, HB = 58, A = 30, TK = 1.3, DAY = 1.4, FAN = 7, LEAN = 9;
const LLEG = HB / Math.cos((A * Math.PI) / 180), LP = LLEG * 0.8, BOOKED = 2;
const NAMES = ["today", "+1 day", "+2 days", "+3 days"];
const rad = (d) => (d * Math.PI) / 180;
const frontTh = (i) => A + 1.2 + (N - 1 - i) * DAY, backTh = (i) => -(A + 1.2 + (N - 1 - i) * FAN);

function mount({ stage, svg, read }, value) {
  const bag = disposer();
  let stag = value;

  const C = Cam(45, 0.5, 2.35);
  const foot = LLEG * Math.sin(rad(A));
  fit(C, [[0, -foot, 0], [W, foot + 2, 0], [W, -foot, 0], [0, foot + 2, 0], [0, 0, HB + 4], [W, 0, HB + 4]], 200, 170);
  const P = proj(C), front = facing(C);

  /** A plate hanging from the binding at angle th (positive leans to the front): face, back, and a point mapper. */
  const plate = (th) => {
    const s = Math.sin(rad(th)), c = Math.cos(rad(th));
    const w = (u, v) => P(u, v * s, HB - v * c);
    const wb = (u, v) => P(u, v * s - TK * c * Math.sign(th || 1), HB - v * c - TK * s * Math.sign(th || 1));
    return { w, wb };
  };
  const pageShape = fillet([[3, 3], [W - 3, 3], [W - 3, LP], [3, LP]], [1.2, 1.2, 3, 3]);
  const legShape = fillet([[0, 0], [W, 0], [W, LLEG], [0, LLEG]], [1.2, 1.2, 2.4, 2.4]);

  const g = mk("g", {}, svg);
  const gBack = mk("g", {}, g);
  // the stand: back leg painted first, then the front leg
  const legs = [-A, A].map((th) => ({ th, back: mk("path", { class: "lo" }, g), face: mk("path", { class: "sil" }, g) }));
  const gFront = mk("g", {}, g);
  const bar = solid(g);
  {
    const [ring, inner] = rings(-3, -3.2, W + 3, 3.2, 3, 1.2);
    put(bar, prism(P, front, ring, inner, HB - 2.5, HB + 3));
  }
  legs.forEach((l) => {
    const { w, wb } = plate(l.th);
    l.back.setAttribute("d", poly(legShape.map((p) => wb(p[0], p[1]))));
    l.face.setAttribute("d", poly(legShape.map((p) => w(p[0], p[1]))));
  });

  const pages = [];
  for (let i = 0; i < N; i++) {
    const grp = mk("g", {}, gFront);
    const back = mk("path", { class: "lo" }, grp), face = mk("path", { class: "sil" }, grp);
    const head = mk("path", { class: "nf" }, grp), block = mk("path", { class: "nf lo" }, grp);
    const dots = [];
    for (let k = 0; k <= i; k++) dots.push(mk("circle", { r: 1.1, class: "dot off" }, grp));
    const th0 = i < BOOKED ? backTh(i) : i === BOOKED ? frontTh(i) + LEAN : frontTh(i);
    pages.push({ grp, back, face, head, block, dots, a: tween(th0), drawn: NaN, side: 0 });
  }

  function drawPage(i, th) {
    const pg = pages[i];
    if (th === pg.drawn) return;
    pg.drawn = th;
    const { w, wb } = plate(th);
    pg.back.setAttribute("d", poly(pageShape.map((p) => wb(p[0], p[1]))));
    pg.face.setAttribute("d", poly(pageShape.map((p) => w(p[0], p[1]))));
    pg.head.setAttribute("d", seg(w(7, 13), w(W - 7, 13)));
    pg.block.setAttribute("d", poly(fillet([[W / 2 - 13, 19], [W / 2 + 13, 19], [W / 2 + 13, 40], [W / 2 - 13, 40]], [3, 3, 3, 3]).map((p) => w(p[0], p[1]))));
    pg.dots.forEach((d, k) => place(d, w(W / 2 + (k - (pg.dots.length - 1) / 2) * 4, 8.5)));
  }

  // pages behind the binding are painted before the stand, outermost first; pages in front after it, innermost first
  function order(now) {
    const back = [], fr = [];
    pages.forEach((pg, i) => (tval(pg.a, now) < 0 ? back : fr).push(i));
    back.sort((x, y) => tval(pages[x].a, now) - tval(pages[y].a, now)).forEach((i) => gBack.appendChild(pages[i].grp));
    fr.sort((x, y) => tval(pages[x].a, now) - tval(pages[y].a, now)).forEach((i) => gFront.appendChild(pages[i].grp));
  }

  const L = register(stage, (_dt, now) => {
    let m = false;
    pages.forEach((pg, i) => { drawPage(i, tval(pg.a, now)); if (!tdone(pg.a, now)) m = true; });
    if (m) order(now);
    return m;
  });
  bag.add(L.unregister);

  let act = -2;
  function setActive(a) {
    if (a === act) return;
    const now = performance.now(), show = a < 0 ? BOOKED : a, from = a >= 0 ? a : BOOKED;
    act = a;
    pages.forEach((pg, i) => {
      tset(pg.a, i < show ? backTh(i) : i === show ? frontTh(i) + LEAN : frontTh(i), now, Math.abs(i - from) * stag);
      pg.face.classList.toggle("hi", i === show);
      pg.dots.forEach((d) => d.setAttribute("class", i === show ? "dot" : "dot off"));
    });
    read.textContent = a < 0 ? "rest" : NAMES[a];
    order(now);
    L.wake();
  }

  // hit: the pointer on a fixed plane halfway up the stand; its width is cut into the four days
  function hit([sx, sy]) {
    const [x, y] = unproj(C, sx, sy, HB / 2);
    if (x < -6 || x > W + 6 || Math.abs(y) > LLEG * 0.6) return -1;
    return clamp(Math.floor((x / W) * N), 0, N - 1);
  }

  setActive(-1);
  bag.add(pointer(stage, { move: (p) => setActive(hit(p)), leave: () => setActive(-1) }));
  bag.add(() => svg.replaceChildren());

  return { set: (v) => { stag = v; }, destroy: bag.dispose };
}

hairline({
  name: "calendar",
  means: "A flip calendar open on the booked day; point along it to pick a day and the pages flip over to it.",
  rules: [1, 2, 5, 8],
  range: [0, 40, 90],
  tour: [[134, 150], [220, 193], null],
  mount,
});
