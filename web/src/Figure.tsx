import { useEffect, useRef, useState } from "react";

/* The line figures. Each shows its still SVG first, then the live Hairline figure
   (web/public/hairline, MIT) takes its place: it answers the pointer, and walks
   one lap on its own the first time it is seen. If the scripts fail, the still
   picture stays. Reduced motion: the kernel lands every move at once and skips the lap. */

export type FigureName = "rack" | "rerouted" | "calendar";

/* both in the figure's 400 × 320 frame: the still SVG's viewBox, and how far
   the drawing reaches while it moves (measured, plus a stroke's room) */
const CROP: Record<FigureName, [number, number, number, number]> = {
  rack: [111.6, 10.8, 201.2, 240.8], rerouted: [79.1, 57.2, 261.4, 183.9], calendar: [85.2, 57.4, 241.7, 220.8],
};
const REACH: Record<FigureName, [number, number, number, number]> = {
  rack: [102.7, 8.8, 314.8, 262.3], rerouted: [77.1, 47.2, 342.5, 243], calendar: [83.2, 55.4, 329, 280.2],
};

interface Live { set(v: number): void; destroy(): void }
interface Spec {
  name: string; range: [number, number, number]; tour: ([number, number] | null)[] | null;
  mount(host: { stage: HTMLElement; svg: SVGSVGElement; read: { textContent: string } }, value: number): Live;
}
interface Kernel {
  inject(root: Document): void;
  mk(tag: string, attrs: Record<string, string>, parent: Element): SVGSVGElement;
  tour(stage: HTMLElement, stops: Spec["tour"], onStop: (i: number) => void): { stop(): void };
  LAP: NonNullable<Spec["tour"]>;
}
declare global { interface Window { HL?: Kernel; hairline?: (f: Spec) => void } }

const specs: Partial<Record<string, Spec>> = {};
let loading: Promise<void> | null = null;
const script = (src: string, module = false) => new Promise<void>((ok, fail) => {
  const s = document.createElement("script");
  if (module) s.type = "module"; // each figure keeps its own top-level names
  s.src = src; s.onload = () => ok(); s.onerror = () => fail(new Error(src));
  document.head.append(s);
});
const load = () => (loading ??= (async () => {
  window.hairline = (f) => { specs[f.name] = f; };
  await script("/hairline/kernel.js");
  await Promise.all((Object.keys(CROP) as FigureName[]).map((n) => script(`/hairline/${n}.js`, true)));
})());

const pc = (n: number) => `${+n.toFixed(3)}%`;

export function Figure({ name, width, height, className, lazy }: { name: FigureName; width: number; height: number; className?: string; lazy?: boolean }) {
  const box = useRef<HTMLSpanElement>(null);
  const [live, setLive] = useState(false);

  useEffect(() => {
    let gone = false, handle: Live | undefined, lap: { stop(): void } | undefined, stage: HTMLDivElement | undefined;
    load().then(() => {
      const HL = window.HL, spec = specs[name], el = box.current;
      if (gone || !HL || !spec || !el) return;
      HL.inject(document);
      // the 400 × 320 stage, placed so its crop lands exactly on the still picture
      const [x, y, w, h] = CROP[name], [x0, y0, x1, y1] = REACH[name];
      stage = document.createElement("div");
      stage.className = "hl-stage";
      stage.setAttribute("data-hairline", name);
      stage.setAttribute("aria-hidden", "true");
      Object.assign(stage.style, {
        left: pc((-x / w) * 100), top: pc((-y / h) * 100), width: pc((400 / w) * 100), height: pc((320 / h) * 100),
        clipPath: `inset(${pc((y0 / 320) * 100)} ${pc(((400 - x1) / 400) * 100)} ${pc(((320 - y1) / 320) * 100)} ${pc((x0 / 400) * 100)})`,
      });
      el.append(stage);
      const svg = HL.mk("svg", { viewBox: "0 0 400 320", "aria-hidden": "true" }, stage);
      handle = spec.mount({ stage, svg, read: { textContent: "" } }, spec.range[1]);
      const stops = spec.tour ?? HL.LAP;
      lap = HL.tour(stage, stops, (i) => { if (i === stops.length - 1) lap?.stop(); }); // one lap, then it waits for a hand
      setLive(true);
    }).catch(() => { /* the still picture stays */ });
    return () => { gone = true; lap?.stop(); handle?.destroy(); stage?.remove(); setLive(false); };
  }, [name]);

  return (
    <span className={`hl${live ? " hl--live" : ""}${className ? ` ${className}` : ""}`}>
      <span className="hl-box" ref={box}>
        <img src={`/figures/${name}.svg`} alt="" width={width} height={height} loading={lazy ? "lazy" : undefined} />
      </span>
    </span>
  );
}
