import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router";
import { Icon } from "./visuals";

/** Go to any page from the keyboard: Cmd or Ctrl + K, type, Enter. */
export default function Jump({ pages }: { pages: [string, string][] }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [at, setAt] = useState(0);
  const go = useNavigate();
  const found = pages.filter(([, text]) => text.toLowerCase().includes(query.trim().toLowerCase()));
  const open = () => { setQuery(""); setAt(0); dialog.current?.showModal(); };
  const choose = (to: string) => { dialog.current?.close(); go(to); };
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      // Never stack on top of another open dialog.
      if ((e.metaKey || e.ctrlKey) && e.key === "k" && !document.querySelector("dialog[open]")) { e.preventDefault(); open(); }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);
  return (
    <>
      <button type="button" onClick={open}
        className="mb-3 flex w-full items-center gap-2 rounded-lg border border-neutral-200 px-2 py-1.5 text-neutral-500 transition-colors hover:border-neutral-300 hover:bg-neutral-50">
        <Icon name="search" />Jump to a page
        <kbd className="ml-auto rounded border border-neutral-200 px-1.5 font-sans text-xs max-md:hidden">⌘K</kbd>
      </button>
      {createPortal(<dialog ref={dialog} aria-label="Jump to a page" onClick={(e) => e.target === dialog.current && dialog.current.close()}
        className="pop mx-auto mt-24 w-[min(28rem,calc(100vw-2rem))] rounded-2xl border border-neutral-200 bg-white p-2 text-neutral-900 shadow-2xl backdrop:bg-neutral-900/40">
        <input aria-label="Page name" autoFocus className="w-full" value={query}
          onChange={(e) => { setQuery(e.target.value); setAt(0); }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setAt((at + (e.key === "ArrowDown" ? 1 : -1) + found.length) % (found.length || 1));
            }
            if (e.key === "Enter" && found[at]) { e.preventDefault(); choose(found[at][0]); }
          }} />
        <ul className="mt-2 max-h-80 overflow-auto">
          {found.map(([to, text], i) => (
            <li key={to}>
              <button type="button" onClick={() => choose(to)} onPointerEnter={() => setAt(i)} aria-current={i === at}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left ${i === at ? "bg-accent-50 text-accent-800" : ""}`}>
                <Icon name={to} />{text}
              </button>
            </li>
          ))}
          {!found.length && <li className="px-3 py-2 text-neutral-500">No page matches “{query}”</li>}
        </ul>
      </dialog>, document.body)}
    </>
  );
}
