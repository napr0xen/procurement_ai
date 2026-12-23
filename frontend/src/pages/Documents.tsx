import { useEffect, useState } from "react";
import { api, type Json } from "../api";
import { Badge, Button, Card, Empty, ErrorText, Field, label, Load, Page, useAction, useCan, useLoad } from "../ui";
import SourceViewer from "../SourceViewer";

export const TYPES = ["quotation", "purchase_order", "grn", "invoice", "rfq", "requisition"];

export function Uploader({ requestId, docType, onDone }: { requestId?: number; docType?: string; onDone: () => void }) {
  const { run, error, busy } = useAction();
  const [type, setType] = useState(docType ?? "unknown");
  const send = (files: FileList) =>
    run(async () => {
      for (const file of files) {
        const body = new FormData();
        body.set("file", file);
        body.set("doc_type", type);
        if (requestId) body.set("request_id", String(requestId));
        await api.post("/documents", body);
        onDone();
      }
    });
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-end gap-2">
        {!docType && (
          <Field label="Document type">
            <select value={type} onChange={(e) => setType(e.target.value)}>
              <option value="unknown">Detect automatically</option>
              {TYPES.map((t) => <option key={t} value={t}>{label(t)}</option>)}
            </select>
          </Field>
        )}
        <Field label={busy ? "Uploading…" : "Upload PDF, image, Excel or CSV"}>
          <input type="file" multiple disabled={busy} accept=".pdf,.png,.jpg,.jpeg,.xlsx,.xls,.csv"
            onChange={(e) => { const el = e.target; if (el.files?.length) void send(el.files).then(() => { el.value = ""; }); }} />
        </Field>
      </div>
      <ErrorText>{error}</ErrorText>
    </div>
  );
}

export default function Documents() {
  const list = useLoad("/documents");
  const suppliers = useLoad("/suppliers");
  const can = useCan();
  const { run, error } = useAction();
  const [viewing, setViewing] = useState<number | null>(null);
  const processing = list.data?.some((d: Json) => d.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const t = setInterval(() => void list.reload(), 1500);
    return () => clearInterval(t);
  }, [processing]);
  const reprocess = (d: Json, supplierId?: string) =>
    run(async () => {
      await api.post(`/documents/${d.id}/reprocess${supplierId ? `?supplier_id=${supplierId}` : ""}`);
      await list.reload();
    });

  return (
    <Page title="Document centre">
      {(can("procure") || can("finance")) && (
        <Card title="Upload">
          <Uploader onDone={() => void list.reload()} />
          <p className="mt-2 text-neutral-500">Quotations are uploaded from their procurement request. Purchase orders, delivery notes and invoices can be uploaded here.</p>
        </Card>
      )}
      <ErrorText>{error}</ErrorText>
      <Load of={list}>{(data) => data.length === 0 ? <Empty>No documents yet.</Empty> : (
        <Card>
          <table className="stack">
            <thead><tr><th>File</th><th>Type</th><th>Status</th><th>Note</th><th>Uploaded</th><th>Actions</th></tr></thead>
            <tbody>
              {data.map((d: Json) => (
                <tr key={d.id}>
                  <td className="font-medium wrap-anywhere">{d.filename}</td>
                  <td data-label="Type">{label(d.doc_type)}</td>
                  <td data-label="Status"><Badge>{d.status}</Badge></td>
                  <td className="max-w-sm text-amber-800">{d.error}</td>
                  <td data-label="Uploaded" className="whitespace-nowrap">{d.created_at.slice(0, 10)}</td>
                  <td><div className="flex flex-wrap gap-2">
                    <Button onClick={() => setViewing(d.id)}>Review</Button>
                    {(can("procure") || can("finance")) && <Button onClick={() => void reprocess(d)}>Reprocess</Button>}
                    {can("procure") && d.error?.includes("supplier") && (
                      <select aria-label="Assign supplier and reprocess" defaultValue="" onChange={(e) => void reprocess(d, e.target.value)}>
                        <option value="" disabled>Assign supplier…</option>
                        {suppliers.data?.map((s: Json) => <option key={s.id} value={s.id}>{s.name}</option>)}
                      </select>
                    )}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}</Load>
      {viewing !== null && <SourceViewer documentId={viewing} onClose={() => setViewing(null)} />}
    </Page>
  );
}
