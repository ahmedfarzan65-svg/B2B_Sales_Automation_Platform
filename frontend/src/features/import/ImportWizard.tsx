import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Button, CheckboxField, controlStyles, FigureStrip, FormError, PageHeader, Panel, SelectField, StatFigure, TextField,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber, humanize } from "@/lib/format";
import { saveText, splitList, toCsv, useCustomFields } from "../prospecting/utils";
import { checkFile, DEDUPE, type CommitResult, type CompanyResult, type Preview, type RowError } from "./model";

const STEPS = ["Choose file", "Map columns", "Review and import", "Done"];

export default function ImportWizard() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const base = `/app/w/${ws.id}`;
  const custom = useCustomFields("contact").data ?? [];
  const [kind, setKind] = useState<"leads" | "companies">("leads");
  const [file, setFile] = useState<File>();
  const [step, setStep] = useState(0);
  const [preview, setPreview] = useState<Preview>();
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [dedupe, setDedupe] = useState("merge_review");
  const [listName, setListName] = useState("");
  const [tags, setTags] = useState("");
  const [purchased, setPurchased] = useState(false);
  const [result, setResult] = useState<CommitResult | CompanyResult>();
  const [fileError, setFileError] = useState<string>();

  const form = (m?: Record<string, string>) => {
    const data = new FormData();
    data.append("file", file!);
    if (m) data.append("mapping", JSON.stringify(m));
    return data;
  };
  const upload = useMutation({
    mutationFn: (m?: Record<string, string>) => api.post<Preview>(wsPath(ws.id, "leads/import/preview"), form(m)),
    onSuccess: (p, m) => {
      setPreview(p);
      setMapping(p.mapping);
      setStep(m ? 2 : 1);
    },
  });
  const companies = useMutation({
    mutationFn: () => api.post<CompanyResult>(wsPath(ws.id, "companies/import"), form()),
    onSuccess: (r) => {
      setResult(r);
      setStep(3);
      return qc.invalidateQueries({ queryKey: ["ws", ws.id] });
    },
  });
  const commit = useMutation({
    mutationFn: () => api.post<CommitResult>(wsPath(ws.id, "leads/import/commit"), {
      preview_id: preview!.preview_id, dedupe_mode: dedupe, purchased,
      ...(listName.trim() ? { list_name: listName.trim() } : {}),
      tags: splitList(tags),
    }),
    onSuccess: (r) => {
      setResult(r);
      setStep(3);
      return qc.invalidateQueries({ queryKey: ["ws", ws.id] });
    },
  });
  const restart = () => {
    setStep(0);
    setFile(undefined);
    setPreview(undefined);
    setResult(undefined);
    upload.reset();
    commit.reset();
    companies.reset();
  };
  const error = upload.error ?? commit.error ?? companies.error;
  const mapped = Object.values(mapping).filter(Boolean);
  const targets = [...(preview?.targets ?? []), ...custom.map((c) => `custom.${c.key}`)];

  return (
    <>
      <PageHeader title="Import" description="CSV or Excel, up to 5 MB. Nothing is saved until you confirm." />
      <ol aria-label="Progress" className="mb-6 flex flex-wrap gap-x-6 gap-y-2">
        {STEPS.map((s, i) => (
          <li key={s} aria-current={i === step ? "step" : undefined}
            className={cn("flex items-center gap-2 border-b-2 pb-1", i === step ? "border-accent font-medium" : "border-transparent text-muted")}>
            {i < step ? <Check className="size-4 text-success" aria-label="Completed" /> : <span className="tabular">{i + 1}.</span>}{s}
          </li>
        ))}
      </ol>
      <div className="max-w-4xl space-y-4">
        <FormError message={error ? errorMessage(error) : undefined} />

        {step === 0 && (
          <Panel title="Choose a file">
            <form className="flex max-w-lg flex-col gap-4" onSubmit={(e) => {
              e.preventDefault();
              const problem = checkFile(file);
              setFileError(problem);
              if (problem) return;
              if (kind === "leads") upload.mutate(undefined);
              else companies.mutate();
            }}>
              <SelectField label="What the file contains" value={kind} onChange={(e) => setKind(e.target.value as "leads")}
                options={[{ value: "leads", label: "People (creates contacts, companies and leads)" }, { value: "companies", label: "Companies only" }]}
                hint={kind === "companies" ? "Company files are imported at once, matching columns by name." : "The first row must be column names."} />
              <div className="flex flex-col gap-1.5">
                <label htmlFor="import-file" className="font-medium">File</label>
                <input id="import-file" type="file" accept=".csv,.tsv,.txt,.xlsx" aria-invalid={fileError ? true : undefined}
                  onChange={(e) => {
                    setFile(e.target.files?.[0]);
                    setFileError(undefined);
                  }} className={cn(controlStyles, "py-1.5")} />
                {fileError && <p role="alert" className="text-[13px] text-danger">{fileError}</p>}
              </div>
              <div>
                <Button type="submit" variant="primary" permission="leads.import" loading={upload.isPending || companies.isPending}>
                  {kind === "leads" ? "Upload and preview" : "Import companies"}
                </Button>
              </div>
            </form>
          </Panel>
        )}

        {step === 1 && preview && (
          <Panel title="Map columns" description={`${preview.filename}: ${formatNumber(preview.total_rows)} rows`}>
            <div className="divide-y divide-line">
              {preview.headers.filter(Boolean).map((h) => (
                <div key={h} className="grid items-center gap-2 py-2 sm:grid-cols-[1fr_1fr_16rem]">
                  <span className="break-all font-medium">{h}</span>
                  <span className="truncate text-[13px] text-muted">{preview.sample.map((s) => s.data[preview.mapping[h] ?? ""]).filter(Boolean).slice(0, 2).join(", ")}</span>
                  <select aria-label={`Field for column ${h}`} className={cn(controlStyles, "h-9")} value={mapping[h] ?? ""}
                    onChange={(e) => setMapping({ ...mapping, [h]: e.target.value })}>
                    <option value="">Do not import</option>
                    {targets.map((t) => <option key={t} value={t} disabled={mapping[h] !== t && mapped.includes(t)}>{humanize(t.replace("custom.", ""))}</option>)}
                  </select>
                </div>
              ))}
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button variant="primary" loading={upload.isPending} disabled={!mapped.length}
                onClick={() => upload.mutate(Object.fromEntries(Object.entries(mapping).filter(([, v]) => v)))}>Check rows</Button>
              <Button onClick={restart}>Choose another file</Button>
            </div>
          </Panel>
        )}

        {step === 2 && preview && (
          <>
            <FigureStrip>
              <StatFigure label="Rows" value={preview.total_rows} />
              <StatFigure label="Ready to import" value={preview.valid_rows} />
              <StatFigure label="Rejected" value={preview.rejected_rows} />
              <StatFigure label="Already known or repeated" value={preview.duplicate_rows} />
            </FigureStrip>
            {preview.errors.length > 0 && <RowErrors errors={preview.errors} />}
            <Panel title="When a contact already exists">
              <fieldset className="flex flex-col gap-2">
                <legend className="sr-only">Duplicate handling</legend>
                {DEDUPE.map((d) => (
                  <div key={d.value} className="flex gap-2">
                    <input type="radio" id={`dedupe-${d.value}`} name="dedupe" className="mt-1" aria-describedby={`dedupe-${d.value}-help`}
                      checked={dedupe === d.value} onChange={() => setDedupe(d.value)} />
                    <div>
                      <label htmlFor={`dedupe-${d.value}`} className="font-medium">{d.label}</label>
                      <p id={`dedupe-${d.value}-help`} className="text-[13px] text-muted">{d.help}</p>
                    </div>
                  </div>
                ))}
              </fieldset>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <TextField label="Add to list (optional)" hint="Created if it does not exist." value={listName} maxLength={120} onChange={(e) => setListName(e.target.value)} />
                <TextField label="Tags (optional)" hint="Separate with commas." value={tags} onChange={(e) => setTags(e.target.value)} />
              </div>
              <div className="mt-4">
                <CheckboxField label="This data was bought from a third party" checked={purchased} onCheckedChange={(v) => setPurchased(v === true)} />
              </div>
            </Panel>
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" permission="leads.import" loading={commit.isPending} disabled={!preview.valid_rows}
                onClick={() => commit.mutate()}>Import {formatNumber(preview.valid_rows)} rows</Button>
              <Button onClick={() => setStep(1)}>Change mapping</Button>
              <Button variant="ghost" onClick={restart}>Cancel</Button>
            </div>
          </>
        )}

        {step === 3 && result && (
          <>
            <FigureStrip>
              {"created_leads" in result ? <>
                <StatFigure label="New leads" value={result.created_leads} />
                <StatFigure label="New contacts" value={result.created_contacts} />
                <StatFigure label="New companies" value={result.created_companies} />
                <StatFigure label="Updated" value={result.updated} />
                <StatFigure label="Skipped" value={result.skipped} />
              </> : <>
                <StatFigure label="New companies" value={result.created} />
                <StatFigure label="Already known" value={result.matched} />
              </>}
              <StatFigure label="Rejected rows" value={result.rejected_rows} />
            </FigureStrip>
            {result.errors.length > 0 && <RowErrors errors={result.errors} />}
            {"conflicts" in result && result.conflicts.length > 0 && (
              <Panel title="Values to review" description="The existing value was kept. Open the contact to change it." flush>
                <ul>
                  {result.conflicts.map((c, i) => (
                    <li key={i} className="flex flex-wrap gap-x-3 border-b border-line px-5 py-2 last:border-0">
                      <span className="tabular text-muted">Row {c.row}</span>
                      <span className="min-w-0 flex-1 break-words">{humanize(c.field)}: kept “{c.current}”, file has “{c.incoming}”</span>
                      <Link className="text-accent hover:underline" to={`${base}/contacts/${c.contact_id}`}>Open contact</Link>
                    </li>
                  ))}
                </ul>
              </Panel>
            )}
            <div className="flex flex-wrap gap-2">
              <Button variant="primary" asChild>
                <Link to={"created_leads" in result ? (result.list_id ? `${base}/lists/${result.list_id}` : `${base}/leads`) : `${base}/companies`}>
                  View {"created_leads" in result ? (result.list_id ? "list" : "leads") : "companies"}
                </Link>
              </Button>
              <Button onClick={restart}>Import another file</Button>
            </div>
          </>
        )}
      </div>
    </>
  );
}

function RowErrors({ errors }: { errors: RowError[] }) {
  return (
    <Panel title="Rows with problems" description="These rows are not imported. Fix them and upload again." flush
      actions={<Button size="sm" onClick={() => saveText("import-errors.csv",
        toCsv([["row", "field", "reason"], ...errors.map((e) => [e.row, e.field, e.reason])]))}>Download errors</Button>}>
      <div className="max-h-72 overflow-auto">
        <table className="w-full text-left">
          <caption className="sr-only">Rejected rows</caption>
          <thead><tr className="border-b border-line bg-paper text-[13px] text-muted">
            {["Row", "Field", "Problem"].map((h) => <th key={h} scope="col" className="px-4 py-2 font-medium">{h}</th>)}
          </tr></thead>
          <tbody>
            {errors.map((e, i) => (
              <tr key={i} className="border-b border-line last:border-0">
                <td className="tabular px-4 py-1.5">{e.row}</td>
                <td className="px-4 py-1.5">{e.field ? humanize(e.field) : "–"}</td>
                <td className="px-4 py-1.5">{humanize(e.reason)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
