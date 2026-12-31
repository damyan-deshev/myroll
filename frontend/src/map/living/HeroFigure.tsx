import { useEffect, useRef, useState } from "react";
import type { Carving } from "../../types";

export function HeroFigure({ design, large = false }: { design: Carving; large?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const drag = useRef<{ x: number; angle: number } | undefined>(undefined);
  const [angle, turn] = useState(-0.32);
  const [failed, fail] = useState(false);
  const size = large ? 560 : 160;
  useEffect(() => {
    let stale = false;
    const tick = requestAnimationFrame(() => {
      void import("./heroStudio.js")
        .then(({ paint }) => {
          if (!stale && ref.current) {
            paint(ref.current, design, angle, !large);
            ref.current.dataset.ready = "true";
          }
        })
        .catch(() => {
          if (!stale) fail(true);
        });
    });
    return () => {
      stale = true;
      cancelAnimationFrame(tick);
    };
  }, [angle, design, large]);
  if (failed) return large ? <span>За преглед на фигурката включи WebGL.</span> : null;
  return (
    <canvas
      className={large ? "hero-turntable" : "hero-icon"}
      width={size}
      height={size}
      ref={ref}
      role="img"
      aria-label="Миниатюра на героя"
      tabIndex={large ? 0 : undefined}
      title={large ? "Завърти с влачене или със стрелките" : undefined}
      onKeyDown={(e) => {
        if (large && ["ArrowLeft", "ArrowRight"].includes(e.key)) {
          e.preventDefault();
          turn(angle + (e.key === "ArrowLeft" ? -0.34 : 0.34));
        }
      }}
      onPointerDown={(e) => {
        if (!large) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { x: e.clientX, angle };
      }}
      onPointerMove={(e) => {
        if (large && drag.current) turn(drag.current.angle + (e.clientX - drag.current.x) * 0.023);
      }}
      onLostPointerCapture={() => (drag.current = undefined)}
    />
  );
}

const options = {
  frame: ["Телосложение", { regular: "Средно", small: "Дребно", tall: "Високо", stout: "Набито" }],
  head: [
    "Глава",
    {
      plain: "Човешка",
      elf: "Елфски уши",
      horns: "Рога",
      tusks: "Бивни",
      cat: "Котка",
      rabbit: "Заек",
      wolf: "Вълк",
      dragon: "Дракон",
      bird: "Птица",
      frog: "Жаба",
      antlers: "Еленови рога",
      mouse: "Мишка"
    }
  ],
  hair: [
    "Коса",
    {
      bare: "Без коса",
      crop: "Къса",
      bob: "До ушите",
      mane: "Грива",
      braid: "Плитка",
      braids: "Две плитки",
      bun: "Кок",
      crest: "Гребен"
    }
  ],
  hat: [
    "На главата",
    {
      none: "Без шапка",
      hood: "Качулка",
      brim: "С периферия",
      point: "Островърха шапка",
      helm: "Шлем",
      turban: "Тюрбан",
      crown: "Корона"
    }
  ],
  coat: ["Облекло", { tunic: "Туника", robe: "Роба", cloak: "Наметало", armor: "Броня", jacket: "Палто" }],
  detail: [
    "Отличителен белег",
    {
      none: "Без белег",
      beard: "Брада",
      scarf: "Шал",
      patch: "Превръзка",
      flower: "Цвете",
      plume: "Перо",
      glasses: "Очила",
      mask: "Маска",
      pendant: "Медальон"
    }
  ],
  hand: [
    "В ръката",
    {
      none: "Празна",
      bow: "Лък",
      staff: "Жезъл",
      sword: "Меч",
      axe: "Брадва",
      hammer: "Чук",
      spear: "Копие",
      daggers: "Ками",
      wand: "Пръчка",
      lute: "Лютня",
      book: "Книга",
      lantern: "Фенер",
      shield: "Щит"
    }
  ],
  back: [
    "Допълнение",
    {
      none: "Без",
      pack: "Раница",
      wings: "Крила",
      tail: "Опашка",
      quiver: "Колчан",
      shield: "Щит",
      cape: "Пелерина"
    }
  ]
} as const;
const pigments = { cloth: "Плат", accent: "Украса", timber: "Лице", hair_color: "Коса" };
export function parseCarving(raw: unknown): Carving | undefined {
  if (!raw || typeof raw !== "object") return;
  const source = raw as Record<string, unknown>,
    result: Record<string, string> = {};
  for (const [key, [, choices]] of Object.entries(options)) {
    const value = source[key];
    if (typeof value !== "string" || !Object.hasOwn(choices, value)) return;
    result[key] = value;
  }
  for (const key of Object.keys(pigments)) {
    const value = source[key];
    if (typeof value !== "string" || !/^#[0-9a-f]{6}$/i.test(value)) return;
    result[key] = value;
  }
  return result as Carving;
}
export function MiniatureEditor({
  design,
  set,
  location
}: {
  design: Carving;
  set: (v: Carving) => void;
  location?: "case" | "board" | null;
}) {
  return (
    <section className="pc-sculpt" aria-label="Фигурка на героя">
      <div className="pc-plinth">
        <HeroFigure design={design} large />
        <small>Плъзни, за да завъртиш</small>
      </div>
      <div className="pc-cut">
        <strong>Фигурка на героя</strong>
        <small>
          {location === "board"
            ? "На картата"
            : location === "case"
              ? "В кутийката"
              : "При запис ще е в кутийката."}
        </small>
        <div className="pc-palette">
          {Object.entries(pigments).map(([k, label]) => (
            <label key={k}>
              <input
                type="color"
                value={design[k as keyof Carving]}
                onChange={(e) => set({ ...design, [k]: e.target.value })}
              />
              {label}
            </label>
          ))}
        </div>
        <details>
          <summary>Промени силуета</summary>
          <div className="pc-cuts">
            {Object.entries(options).map(([k, [label, items]]) => (
              <label key={k}>
                {label}
                <select
                  value={design[k as keyof Carving]}
                  onChange={(e) => set({ ...design, [k]: e.target.value })}
                >
                  {Object.entries(items).map(([id, name]) => (
                    <option key={id} value={id}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
        </details>
      </div>
    </section>
  );
}
