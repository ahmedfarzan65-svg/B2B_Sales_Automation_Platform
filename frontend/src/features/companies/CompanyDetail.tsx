import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { Button, ConfirmDialog, ErrorState, LoadingBlock, PageHeader, Panel, Tabs, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";
import { EmailBadge, Facts, ProvenanceTable } from "../prospecting/bits";
import { Timeline } from "../prospecting/Timeline";
import { personName, type Company, type Contact, type Provenance } from "../prospecting/types";
import { safeUrl, useCustomFields } from "../prospecting/utils";
import { CompanyForm } from "./CompanyForm";

export default function CompanyDetail() {
  const ws = useWorkspace();
  const { companyId = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const base = `/app/w/${ws.id}`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "companies", companyId],
    queryFn: ({ signal }) => api.get<Company & { provenance: Provenance[] }>(wsPath(ws.id, `companies/${companyId}`), undefined, signal),
  });
  const contacts = useQuery({
    queryKey: ["ws", ws.id, "contacts", { company_id: companyId }],
    queryFn: ({ signal }) => api.list<Contact>(wsPath(ws.id, "contacts"), { company_id: companyId, page_size: 100 }, signal),
  });
  const fields = useCustomFields("company").data ?? [];
  if (query.isPending) return <LoadingBlock rows={8} />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const c = query.data;
  const custom = (c.attributes.custom ?? {}) as Record<string, unknown>;
  const tech = c.attributes.tech_stack;
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id] });
  return (
    <>
      <PageHeader title={c.name} back={{ to: `${base}/companies`, label: "Companies" }}
        description={safeUrl(c.website_url)
          ? <a href={safeUrl(c.website_url)} target="_blank" rel="noreferrer noopener" className="text-accent hover:underline">{c.domain ?? c.website_url}</a>
          : c.domain}
        actions={<>
          <CompanyForm company={c} trigger={<Button permission="leads.write">Edit</Button>} onSaved={refresh} />
          <ConfirmDialog danger title={`Delete ${c.name}?`} confirmLabel="Delete company"
            consequence={<p>Its contacts stay but lose this link, and company-only leads are removed. This cannot be undone.</p>}
            trigger={<Button variant="ghost" permission="leads.delete">Delete</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `companies/${c.id}`));
              toast.success("Company deleted");
              await refresh();
              await navigate(`${base}/companies`);
            }} />
        </>} />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0">
          <Tabs label="Company sections" tabs={[
            { value: "overview", label: "Overview", content: (
              <Panel>
                <Facts items={[
                  ["Industry", c.industry], ["Employees", c.employee_count === null ? "" : formatNumber(c.employee_count)],
                  ["Location", c.geography], ["Revenue band", c.revenue_band],
                  ["Technology", Array.isArray(tech) ? tech.join(", ") : ""], ["Last updated", formatDateTime(c.updated_at)],
                  ...fields.map((d) => [d.label, custom[d.key] === undefined ? "" : String(custom[d.key])] as const),
                ]} />
                {c.description && <p className="mt-4 whitespace-pre-wrap break-words border-t border-line pt-4">{c.description}</p>}
              </Panel>
            ) },
            { value: "contacts", label: `Contacts (${c.contact_count ?? 0})`, content: (
              <Panel flush>
                {contacts.isPending ? <div className="p-5"><LoadingBlock /></div>
                  : contacts.error ? <ErrorState error={contacts.error} onRetry={() => void contacts.refetch()} />
                    : contacts.data.data.length === 0 ? (
                      <div className="flex flex-col items-start gap-2 p-5">
                        <p className="text-muted">No contacts at this company yet.</p>
                        <Button asChild size="sm"><Link to={`${base}/contacts`}>Add a contact</Link></Button>
                      </div>
                    ) : (
                      <ul>
                        {contacts.data.data.map((p) => (
                          <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-5 py-3 last:border-0">
                            <Link to={`${base}/contacts/${p.id}`} className="font-medium text-accent hover:underline">{personName(p)}</Link>
                            <span className="min-w-0 flex-1 truncate text-muted">{p.job_title ? humanize(p.job_title) : ""}</span>
                            {p.email && <span className="break-all">{p.email}</span>}
                            {p.email && <EmailBadge status={p.email_status} />}
                          </li>
                        ))}
                      </ul>
                    )}
              </Panel>
            ) },
            { value: "provenance", label: "Sources", content: <Panel title="Where the data came from"><ProvenanceTable rows={c.provenance} /></Panel> },
          ]} />
        </div>
        <Panel title="Timeline"><Timeline entity="company" id={c.id} /></Panel>
      </div>
    </>
  );
}
