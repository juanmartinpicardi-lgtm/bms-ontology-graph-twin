// The `/` list above the agent's composer, the way Claude Code shows its commands: type `/` and pick one.
//   ↑ ↓      move            Enter   run it now (on the selection)
//   Tab      fill it in, to add an item or words after it          Esc   close the list
//   a click  fills it in, like Tab (the person then adds words or presses Enter)
import { useEffect, useMemo, useRef, useState } from "react";
import { CornerDownLeft, Slash } from "lucide-react";
import type { Screen } from "../state";
import { matchCommands, parseSlash, runsOn, slashQuery, type SlashCommand } from "./commands";

export function useSlashMenu(text: string, commands: SlashCommand[] | undefined) {
  const [index, setIndex] = useState(0);
  const [closed, setClosed] = useState(false); // Esc: closed until the text stops being a command name
  const q = slashQuery(text);
  const items = useMemo(() => (q === null || !commands ? [] : matchCommands(commands, q)), [q, commands]);
  const open = q !== null && !closed && items.length > 0;
  useEffect(() => setIndex(0), [q]);
  useEffect(() => {
    if (q === null) setClosed(false);
  }, [q]);
  return { open, items, index: Math.min(index, Math.max(0, items.length - 1)), setIndex, close: () => setClosed(true), query: q ?? "" };
}

export type SlashState = ReturnType<typeof useSlashMenu>;

/** Keys for the composer while the list is open. Returns true when it used the key. */
export function slashKey(e: React.KeyboardEvent, m: SlashState, pick: (c: SlashCommand, run: boolean) => void): boolean {
  if (!m.open) return false;
  const n = m.items.length;
  if (e.key === "ArrowDown") m.setIndex((m.index + 1) % n);
  else if (e.key === "ArrowUp") m.setIndex((m.index - 1 + n) % n);
  else if (e.key === "Tab" && !e.shiftKey) pick(m.items[m.index], false);
  else if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) pick(m.items[m.index], true);
  else if (e.key === "Escape") m.close();
  else return false;
  e.preventDefault();
  e.stopPropagation();
  return true;
}

export function SlashMenu({ m, onPick }: { m: SlashState; onPick: (c: SlashCommand, run: boolean) => void }) {
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-i="${m.index}"]`)?.scrollIntoView({ block: "nearest" });
  }, [m.index]);
  if (!m.open) return null;
  return (
    <div className="slash-menu" role="listbox" aria-label="Commands" ref={list}>
      {m.items.map((c, i) => (
        <button
          key={c.name}
          data-i={i}
          role="option"
          aria-selected={i === m.index}
          className={`slash-item${i === m.index ? " on" : ""}`}
          onMouseEnter={() => m.setIndex(i)}
          onMouseDown={(e) => e.preventDefault() /* keep the focus in the composer */}
          onClick={() => onPick(c, false)}
          title={`${c.description}\n${c.builtin ? "Built in" : `v${c.version}${c.source === "edit" ? " · edited on the Memory page" : ""}`}`}
        >
          <span className="slash-name">/{c.name}{c.usage && <i> {c.usage}</i>}</span>
          <span className="slash-desc">{c.description}</span>
        </button>
      ))}
      <div className="slash-foot">
        <span><span className="kbd">↑</span><span className="kbd">↓</span> move</span>
        <span><span className="kbd"><CornerDownLeft size={10} /></span> run</span>
        <span><span className="kbd">Tab</span> add an item</span>
        <span><span className="kbd">Esc</span> close</span>
      </div>
    </div>
  );
}

/** Under the composer, while a command is typed: its argument hint and what it will run on. */
export function SlashHint({ text, commands, screen }: { text: string; commands: SlashCommand[] | undefined; screen: Screen }) {
  const p = parseSlash(text);
  if (!p?.name || !commands) return null;
  const cmd = commands.find((c) => c.name === p.name);
  if (!cmd) {
    // still typing a name some command starts with: nothing to say yet
    if (slashQuery(text) !== null && commands.some((c) => c.name.startsWith(p.name))) return null;
    return <div className="slash-hint bad"><Slash size={12} /> No command /{p.name}. Type / to see the list.</div>;
  }
  return (
    <div className="slash-hint">
      <Slash size={12} />
      <b>/{cmd.name}</b>{cmd.usage && <span className="mute"> {cmd.usage}</span>}
      <span className="grow ellipsis"> · {runsOn(cmd, p.args, screen)}</span>
    </div>
  );
}
