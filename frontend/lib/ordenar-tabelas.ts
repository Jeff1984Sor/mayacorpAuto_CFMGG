/**
 * Ordenação de TODAS as tabelas do sistema, sem mexer em cada tela: clicar no título da coluna ordena (crescente;
 * de novo, decrescente). Instalada uma vez no layout (`instalarOrdenacao`).
 *
 * - Lê o valor do que está escrito na célula (ou de `data-valor`, quando a tela quiser outro): data dd/mm/aaaa,
 *   número / R$ / %, e o resto como texto (pt-BR, com números em ordem natural: CPF/CNPJ, "Caso 2" antes de "Caso 10").
 *   Vazio e "—" ficam sempre no fim.
 * - Move as linhas que o React já desenhou. Linha de detalhe (uma célula só, ocupando várias colunas, logo abaixo de
 *   outra) anda junto com a de cima. Quando a tela redesenha (dados novos), a ordem escolhida é reaplicada.
 * - Linha com `data-fixa` não anda (ex.: "Saldo anterior" no topo do extrato).
 * - Fica de fora: tabela ou coluna com `data-sem-ordem`, tabela paginada no servidor (`data-ordem-servidor`: ela tem
 *   a própria ordenação, `components/mayacorp/ordem.tsx`), título vazio, com caixa de seleção ou ocupando 2+ colunas.
 */

type Dir = "asc" | "desc";
interface Estado {
  col: number;
  dir: Dir;
  obs: MutationObserver;
  agendado: boolean;
}

const estados = new WeakMap<HTMLTableElement, Estado>();
const coll = new Intl.Collator("pt-BR", { numeric: true, sensitivity: "base" });

function valor(cel: Element | undefined): number | string | null {
  if (!cel) return null;
  const bruto = (cel.getAttribute("data-valor") ?? cel.textContent ?? "").replace(/\s+/g, " ").trim();
  if (!bruto || /^[—–-]+$/.test(bruto)) return null;
  const d = bruto.match(/^(\d{2})\/(\d{2})\/(\d{4})(?:[ ,àsT]+(\d{2}):(\d{2}))?/);
  if (d) return Date.UTC(+d[3], +d[2] - 1, +d[1], +(d[4] ?? 0), +(d[5] ?? 0));
  const n = bruto.replace(/ /g, " ").match(/^([-−+]?)\s*(?:R\$\s*)?([-−]?)\s*(\d{1,3}(?:\.\d{3})+|\d+)(,\d+)?\s*(%|h)?$/i);
  if (n) {
    const num = Number(n[3].replace(/\./g, "") + (n[4] ? "." + n[4].slice(1) : ""));
    return (n[1] === "-" || n[1] === "−" || n[2] === "-" || n[2] === "−" ? -1 : 1) * num;
  }
  return bruto;
}

function comparar(a: number | string | null, b: number | string | null): number {
  if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return coll.compare(String(a), String(b));
}

/** Índice real da coluna (somando colSpan das anteriores). */
function indice(th: HTMLTableCellElement): number {
  let i = 0;
  for (let c = th.previousElementSibling; c; c = c.previousElementSibling) i += (c as HTMLTableCellElement).colSpan || 1;
  return i;
}

function celula(tr: HTMLTableRowElement, col: number): Element | undefined {
  let i = 0;
  for (const c of Array.from(tr.cells)) {
    if (i === col) return c;
    i += c.colSpan || 1;
    if (i > col) return undefined;
  }
  return undefined;
}

function ordenavel(th: HTMLTableCellElement): HTMLTableElement | null {
  const tabela = th.closest("table");
  const thead = th.closest("thead");
  if (!tabela || !thead || thead.rows.length !== 1) return null;
  if (tabela.hasAttribute("data-sem-ordem") || tabela.hasAttribute("data-ordem-servidor") || th.hasAttribute("data-sem-ordem")) return null;
  if ((th.colSpan || 1) > 1 || !th.textContent?.trim() || th.querySelector("input,[role=checkbox]")) return null;
  if (!tabela.tBodies.length) return null;
  return tabela;
}

/** Linhas que não andam (ficam no topo): `data-fixa` (ex.: "Saldo anterior") e faixa de uma célula só no começo
 * (ex.: "selecionar todos"). As demais viram grupos: a linha e as de detalhe que vêm logo abaixo dela. */
function grupos(tbody: HTMLTableSectionElement): { fixas: HTMLTableRowElement[]; g: HTMLTableRowElement[][] } {
  const fixas: HTMLTableRowElement[] = [];
  const g: HTMLTableRowElement[][] = [];
  for (const tr of Array.from(tbody.rows)) {
    const faixa = tr.cells.length === 1 && (tr.cells[0].colSpan || 1) > 1;
    if (tr.hasAttribute("data-fixa") || (faixa && !g.length)) fixas.push(tr);
    else if (faixa) g[g.length - 1].push(tr);
    else g.push([tr]);
  }
  return { fixas, g };
}

function aplicar(tabela: HTMLTableElement, e: Estado) {
  for (const tbody of Array.from(tabela.tBodies)) {
    const { fixas, g: gs } = grupos(tbody);
    if (gs.length < 2) continue;
    const ordenados = gs
      .map((g, i) => ({ g, i, v: valor(celula(g[0], e.col)) }))
      .sort((a, b) => {
        // vazio sempre no fim, nas duas direções
        if (a.v === null || b.v === null) return a.v === b.v ? a.i - b.i : a.v === null ? 1 : -1;
        return (e.dir === "asc" ? comparar(a.v, b.v) : comparar(b.v, a.v)) || a.i - b.i;
      });
    const atual = Array.from(tbody.rows);
    const novo = [...fixas, ...ordenados.flatMap((x) => x.g)];
    if (novo.every((tr, i) => tr === atual[i])) continue;
    for (const tr of novo) tbody.appendChild(tr);
  }
  e.obs.takeRecords(); // as mudanças acima são nossas
}

function marcar(tabela: HTMLTableElement, col: number | null, dir?: Dir) {
  tabela.tHead?.querySelectorAll<HTMLTableCellElement>("th").forEach((th) => {
    if (col !== null && indice(th) === col) th.setAttribute("aria-sort", dir === "asc" ? "ascending" : "descending");
    else th.removeAttribute("aria-sort");
  });
}

function clicar(ev: MouseEvent) {
  const alvo = ev.target as HTMLElement | null;
  const th = alvo?.closest?.("th") as HTMLTableCellElement | null;
  if (!th || alvo?.closest("button,a,input,select,label,[role=checkbox]")) return;
  const tabela = ordenavel(th);
  if (!tabela) return;
  const col = indice(th);
  const antes = estados.get(tabela);
  const dir: Dir = antes && antes.col === col && antes.dir === "asc" ? "desc" : "asc";
  let e = antes;
  if (!e) {
    const obs = new MutationObserver(() => {
      const st = estados.get(tabela);
      if (!st || st.agendado) return;
      st.agendado = true;
      requestAnimationFrame(() => {
        st.agendado = false;
        if (!tabela.isConnected) {
          st.obs.disconnect();
          estados.delete(tabela);
          return;
        }
        aplicar(tabela, st);
      });
    });
    for (const tb of Array.from(tabela.tBodies)) obs.observe(tb, { childList: true, subtree: true, characterData: true });
    e = { col, dir, obs, agendado: false };
    estados.set(tabela, e);
  }
  e.col = col;
  e.dir = dir;
  marcar(tabela, col, dir);
  aplicar(tabela, e);
}

function sobre(ev: MouseEvent) {
  const th = (ev.target as HTMLElement | null)?.closest?.("th") as HTMLTableCellElement | null;
  if (!th || th.hasAttribute("data-ordenavel")) return;
  if (ordenavel(th)) {
    th.setAttribute("data-ordenavel", "");
    th.title ||= "Clique para ordenar";
  }
}

/** Liga a ordenação em todas as tabelas da página. Devolve a função que desliga. */
export function instalarOrdenacao(): () => void {
  document.addEventListener("click", clicar);
  document.addEventListener("mouseover", sobre);
  return () => {
    document.removeEventListener("click", clicar);
    document.removeEventListener("mouseover", sobre);
  };
}
