import { useState } from "react";
import { Link } from "react-router";
import { api, type Json } from "../api";
import SourceViewer from "../SourceViewer";
import { Button, Card, ErrorText, label, Page, useAction } from "../ui";

const EXAMPLES = [
  "Which supplier offered the lowest comparable total cost?", "Why was the top supplier ranked first?",
  "Which quotations contain missing information?", "Show products with unusual price increases",
  "Which invoices do not match their purchase orders?", "Which suppliers have the most delivery discrepancies?",
];

export default function Assistant() {
  const [log, setLog] = useState<Json[]>([]);
  const [text, setText] = useState("");
  const [viewing, setViewing] = useState<number | null>(null);
  const { run, error, busy } = useAction();
  const ask = (question: string) => run(async () => {
    const answer = await api.post("/assistant", { question });
    setLog((l) => [{ question, ...answer }, ...l]);
    setText("");
  });
  return (
    <Page title="Procurement assistant">
      <p className="text-neutral-600">Answers are calculated from your organisation's records. It recognises the question types below and does not generate free text.</p>
      <div className="flex flex-wrap gap-2">{EXAMPLES.map((e) => <Button key={e} className="text-left" disabled={busy} onClick={() => void ask(e)}>{e}</Button>)}</div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void ask(text); }}>
        <input aria-label="Question" className="flex-1" value={text} onChange={(e) => setText(e.target.value)} minLength={3} required />
        <Button type="submit" kind="primary" disabled={busy}>Ask</Button>
      </form>
      <ErrorText>{error}</ErrorText>
      {log.map((entry, n) => (
        <Card key={log.length - n} title={entry.question}>
          <p className="whitespace-pre-line">{entry.answer}</p>
          {entry.rows.length > 0 && (
            <table className="mt-2">
              <thead><tr>{Object.keys(entry.rows[0]).map((k) => <th key={k}>{label(k)}</th>)}</tr></thead>
              <tbody>{entry.rows.map((r: Json, i: number) => <tr key={i}>{Object.values(r).map((v, j) => <td key={j}>{String(v)}</td>)}</tr>)}</tbody>
            </table>
          )}
          {entry.citations.length > 0 && (
            <p className="mt-2 text-xs text-neutral-600">
              Sources:{" "}
              {entry.citations.map((c: Json, i: number) => c.document_id
                ? <button key={i} type="button" className="link mr-2" onClick={() => setViewing(c.document_id)}>{c.label}</button>
                : <Link key={i} className="link mr-2" to={c.type === "invoice" ? "/invoices" : "/quotations"}>{c.label}</Link>)}
            </p>
          )}
        </Card>
      ))}
      {viewing !== null && <SourceViewer documentId={viewing} onClose={() => setViewing(null)} />}
    </Page>
  );
}
