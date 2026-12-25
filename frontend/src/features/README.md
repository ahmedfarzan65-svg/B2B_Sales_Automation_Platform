# Adding a feature screen

Create `src/features/<name>/routes.tsx` and the screen files. Nothing shared needs editing:
routes, sidebar items, the Ctrl+K palette and lazy chunks come from the registry.

```tsx
import { Building2 } from "lucide-react";
import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "companies", permission: "leads.read", load: () => import("./Companies"),
    nav: { group: "Prospecting", label: "Companies", icon: Building2, order: 30 } },
  { path: "companies/:companyId", permission: "leads.read", load: () => import("./CompanyDetail") },
]);
```

* Screens are **default exports**. `scope`: `workspace` (default), `platform` (under `/platform-admin/`; `path: ""` is the index), `public`, `account`.
* Nav groups: Workspace, Prospecting, Data intelligence, Campaigns, Conversations, CRM, Insights, Strategist, Settings.
* Keep these paths, the overview ribbon and checklist link to them: `icps leads contacts companies import inbox pipeline settings/mailboxes`.
  `companies`, `contacts`, `leads` are also offered by palette record search (`?q=`), so read `q` via `useTableState`.
* Already taken: `overview`, `settings/{workspace,members,audit,usage,security}`, auth routes, `onboarding`.

## Data

```ts
import { api, wsPath, errorMessage } from "@/lib/api";
const ws = useWorkspace();                                   // @/auth/workspace
useQuery({ queryKey: ["ws", ws.id, "leads", table.params],   // always start keys with ["ws", ws.id, ...]
  queryFn: ({ signal }) => api.list<Lead>(wsPath(ws.id, "leads"), table.params, signal),
  placeholderData: keepPreviousData });
```

`api.get/post/patch/put/delete/list/download`. CSRF, envelope and 401 are handled. `post` accepts `FormData` (CSV upload).
Errors are `ApiError {status, code, message, fields, retryAfter}`. In forms: `applyApiError(form, error)` (`@/lib/forms`)
puts field errors on fields and the rest on `errors.root`. Formatting: `@/lib/format`.

## Permissions

`<Button permission="leads.write">` stays visible, inert, with the reason in a tooltip. Also `disabledReason="..."`.
`<Can permission fallback>` hides; `useCan(code)` returns a boolean. Route `permission` guards the whole screen.

## Primitives (`@/components/ui`)

| Component | Props |
|---|---|
| `PageHeader` | `title` (also sets document title), `description?`, `actions?`, `back?={to,label}` |
| `Panel` | `title?`, `description?`, `actions?`, `flush?` (no padding). Do not tile identical panels |
| `DataTable` | `label, columns, rows, meta, state, getRowId, loading, fetching, error, onRetry, empty={title,description,action}`; optional `searchPlaceholder, filters=[{key,label,options}], onRowClick, bulkActions(ids, clear), toolbar, storageKey`. Virtualises above 60 rows |
| `useTableState` | `({filterKeys, defaultOrdering, pageSize})` gives `params` (for `api.list`), `page,q,ordering,filters,set`. Every filter key must be listed in `filterKeys` |
| column `meta` | `sortKey` (server ordering field), `label` (column menu), `align:"right"`, `className`. `enableHiding:false` keeps a column |
| `TextField TextareaField SelectField` | `label, hint?, error?` plus native props; spread `form.register()`. `SelectField options=[{value,label}]` |
| `CheckboxField SwitchField Checkbox` | `checked, onCheckedChange` (use `Controller`) |
| `Field` | render prop for custom controls: `children(aria)`; style with `controlStyles` |
| `FormError` | `message?` |
| `Button` | `variant: primary/secondary/ghost/danger/link`, `size: sm/md/lg/icon`, `loading, permission, disabledReason, asChild` |
| `Dialog`, `Drawer` | `open, onOpenChange, trigger?, title, description?, footer?, children` |
| `ConfirmDialog` | for send, paid runs, delete, AI writes: `title, consequence, facts=[[label,value]], confirmLabel, danger?, typeToConfirm?, onConfirm` (async; a thrown error stays in the dialog), `trigger` or `open` |
| `Tabs` | `label, tabs=[{value,label,content}], value?, onValueChange?` |
| `Menu MenuItem MenuCheckItem MenuLabel MenuSeparator`, `Tooltip` | Radix dropdown and tooltip |
| `Badge` | `tone: neutral/accent/success/warning/danger` |
| `EmptyState ErrorState Skeleton LoadingBlock` | `EmptyState title, description, action` (always give a next action); `ErrorState error, onRetry` |
| `StatFigure` in `FigureStrip` | `label, value, note?, loading?` (ruled strip, not cards) |
| `PipelineRibbon` | `stages=[{key,label,count,loading?,to?}], animate?` (animate on overview only) |
| `toast` | `toast.success/error/info(title, description?)` |
| `chartColors chartAxis chartGrid chartTooltip` | Recharts styling; give every chart a text/table alternative |

`@xyflow/react` (sequence canvas) and `recharts` are installed; import `@xyflow/react/dist/style.css` in that screen.

## Rules

Tailwind tokens only (`paper surface ink muted line accent navy warning danger success`, `rounded-control`, `rounded-panel`, `shadow-overlay` for overlays only).
No gradients, glows, emoji, all-caps eyebrows or card grids. Sentence case, plain verbs. Wrap wide content in its own
`overflow-x-auto` (and put `min-w-0` on grid/flex children) so the page never scrolls sideways at 375px.

Checks: `npm run build && npm run lint && npm test`.
