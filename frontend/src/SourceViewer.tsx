import { useEffect, useRef, useState } from "react";
import { api, download, type Json } from "./api";
import { Badge, Button, ErrorText, label, Load, useAction, useLoad } from "./ui";

/** Original document next to what was extracted from it. Selecting a value shows where it came from. */
export default function SourceViewer({ documentId, onClose }: { documentId: number; onClose: () => void }) {
  const doc = useLoad(`/documents/${documentId}`);
  const [chosen, setChosen] = useState<Json>(null);
  const [peek, setPeek] = useState<Json>(null);
  const picked = peek ?? chosen;
  const box = useRef<HTMLDivElement>(null);
  const pick = (f: Json) => { setChosen(f); if (f.page && paged) setPage(f.page); };
  const [page, setPage] = useState(1);
  const [image, setImage] = useState("");
  const { run, error } = useAction();
  useEffect(() => { box.current?.scrollIntoView?.({ block: "nearest" }); }, [chosen, image]);
  const paged = doc.data && !doc.data.sheet && (doc.data.mime === "application/pdf" || doc.data.mime.startsWith("image/"));

  useEffect(() => {
    if (!paged) return;
    let url = "";
    void run(async () => {
      url = URL.createObjectURL(await api.blob(`/documents/${documentId}/pages/${page}`));
      setImage(url);
    });
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [documentId, page, paged]);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { dialog.current?.showModal(); }, []);

  return (
    <dialog ref={dialog} aria-label="Source document" onCancel={(e) => { e.preventDefault(); onClose(); }}
      className="m-auto h-[calc(100dvh-1rem)] max-h-none w-[calc(100vw-1rem)] max-w-none rounded-2xl bg-white p-0 text-neutral-900 backdrop:bg-neutral-900/60 md:h-[calc(100dvh-3rem)] md:w-[calc(100vw-3rem)]">
      <div className="flex h-full min-h-0 flex-col">
        <Load of={doc}>{(d) => (
          <>
            <header className="flex flex-wrap items-center gap-2 border-b border-neutral-200 p-3">
              <h2 className="mr-auto min-w-0 break-all">{d.filename}</h2>
              <Badge>{d.status}</Badge>
              <span className="text-xs text-neutral-500">read with {d.engine ?? "—"}</span>
              {paged && d.page_count > 1 && (
                <>
                  <Button disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
                  <span>{page}/{d.page_count}</span>
                  <Button disabled={page === d.page_count} onClick={() => setPage(page + 1)}>Next</Button>
                </>
              )}
              <Button onClick={() => void run(() => download(`/documents/${d.id}/file`, d.filename))}>Download original</Button>
              <Button kind="primary" autoFocus onClick={onClose}>Close</Button>
            </header>
            <ErrorText>{error || d.error}</ErrorText>
            <div className="grid min-h-0 flex-1 content-start gap-3 overflow-auto p-3 lg:content-stretch lg:overflow-hidden lg:grid-cols-[1fr_26rem]">
              <div className="overflow-auto rounded border border-neutral-200 bg-neutral-100">
                {paged && image && (
                  <div className="relative">
                    <img src={image} alt={`Page ${page} of ${d.filename}`} className="w-full" />
                    {picked?.bbox && picked.page === page && (
                      <div ref={box} aria-hidden className="absolute rounded-sm border-2 border-accent-600 bg-accent-400/25 transition-[left,top,width,height] duration-300 ease-out-expo" style={{
                        left: `${picked.bbox[0] * 100 - 0.4}%`, top: `${picked.bbox[1] * 100 - 0.3}%`,
                        width: `${(picked.bbox[2] - picked.bbox[0]) * 100 + 0.8}%`,
                        height: `${(picked.bbox[3] - picked.bbox[1]) * 100 + 0.6}%`,
                      }} />
                    )}
                  </div>
                )}
                {d.sheet && (
                  <table className="bg-white">
                    <tbody>
                      {d.sheet.map((row: Json, i: number) => (
                        <tr key={i}>
                          {row.cells.map((c: Json) => (
                            <td key={c.ref} className={picked?.cell === c.ref && picked.page === row.page ? "bg-accent-200" : ""}>
                              <span className="mr-1 text-[10px] text-neutral-400">{c.ref}</span>{c.text}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
              <div className="min-w-0 overflow-auto [&_td]:px-2 [&_th]:px-2">
                <table>
                  <thead><tr><th>Field</th><th>Extracted value</th><th>Confidence</th></tr></thead>
                  <tbody>
                    {d.fields.map((f: Json) => (
                      <tr key={f.id} className={picked?.id === f.id ? "bg-accent-50" : ""}>
                        <td>{f.line_no ? `Line ${f.line_no} · ` : ""}{label(f.name)}</td>
                        <td>
                          <button type="button" data-field className="text-left underline decoration-dotted"
                            onClick={() => pick(f)} onFocus={() => pick(f)}
                            onPointerEnter={() => { if (!f.page || f.page === page) setPeek(f); }} onPointerLeave={() => setPeek(null)}
                            onKeyDown={(e) => {
                              if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
                              e.preventDefault();
                              const all = [...e.currentTarget.closest("tbody")!.querySelectorAll<HTMLElement>("[data-field]")];
                              all[all.indexOf(e.currentTarget) + (e.key === "ArrowDown" ? 1 : -1)]?.focus();
                            }}>
                            {f.value}
                          </button>
                          {f.cell && <span className="ml-1 text-xs text-neutral-400">{f.cell}</span>}
                        </td>
                        <td><Badge tone={f.confidence >= 0.85 ? "green" : f.confidence >= 0.6 ? "amber" : "red"}>
                          {`${Math.round(f.confidence * 100)}%`}
                        </Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!d.fields.length && <p className="p-3 text-neutral-500">Nothing was extracted.</p>}
              </div>
            </div>
          </>
        )}</Load>
      </div>
    </dialog>
  );
}
