# ProspectFlow frontend blueprint

Sources: `docs/CONTRACTS.md` (binding for UI and conventions) and `backend/var/blueprint.txt` sections 5, 7, 8, 17 and appendix D (plus appendix E for payloads). Requirement IDs refer to section 17.

Order of this document: D (repository recommendations) is placed first, as required, before the architecture in A to C is finalised.

## D. Recommended open-source repositories

Method: each licence file was fetched from `https://raw.githubusercontent.com/<owner>/<repo>/HEAD/<file>` on 2026-12-25 and its header read. Activity and archive status came from `https://api.github.com/repos/<owner>/<repo>` the same day. None of the repositories below was archived. Licences cover the repository named; re-check the file and any per-file headers before copying code.

**Libraries and code we may reuse** (keep the MIT notice with any copied code)

### shadcn/ui
- URL: https://github.com/shadcn-ui/ui
- Stack: React, TypeScript, Tailwind, Radix
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/shadcn-ui/ui/HEAD/LICENSE.md (last push 2026-12-25)
- Reuse: Button, Input, Select, Dialog, AlertDialog, Sheet, DropdownMenu, Tabs, Table, Command, Popover, Toast (Sonner), Form wrappers
- Why suitable: Source is copied into `src/components/ui/`, so we restyle it to our tokens

### Radix Primitives
- URL: https://github.com/radix-ui/primitives
- Stack: React, TypeScript
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/radix-ui/primitives/HEAD/LICENSE (last push 2026-12-25)
- Reuse: Dialog, Menu, Popover, Tabs, Tooltip, Checkbox, Switch focus and ARIA behaviour
- Why suitable: WCAG AA keyboard behaviour without hand-writing focus traps

### TanStack Query
- URL: https://github.com/TanStack/query
- Stack: TypeScript, React adapter
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/TanStack/query/HEAD/LICENSE (last push 2026-12-25)
- Reuse: Query key factory, `placeholderData` pagination, optimistic mutation and invalidation patterns
- Why suitable: Matches our paginated, workspace-scoped API

### TanStack Table
- URL: https://github.com/TanStack/table
- Stack: TypeScript, headless
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/TanStack/table/HEAD/LICENSE (last push 2026-12-25)
- Reuse: Server sorting, filtering, pagination, row selection, column visibility
- Why suitable: One grid for companies, contacts, leads and enrichment

### TanStack Virtual
- URL: https://github.com/TanStack/virtual
- Stack: TypeScript, headless
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/TanStack/virtual/HEAD/LICENSE (last push 2026-12-23)
- Reuse: Row and column virtualiser
- Why suitable: Supports the 10k-row target (NFR-PERF-01)

### bulletproof-react
- URL: https://github.com/alan2207/bulletproof-react
- Stack: React, TypeScript
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/alan2207/bulletproof-react/HEAD/LICENSE (last push 2026-05-14)
- Reuse: Feature folders, API layer, protected routes, error boundaries, testing layout
- Why suitable: Matches the `src/features/<name>/` contract; an architecture guide, not a UI kit

### react-admin
- URL: https://github.com/marmelab/react-admin
- Stack: React, TypeScript, Material UI
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/marmelab/react-admin/HEAD/LICENSE.md (last push 2026-12-23)
- Reuse: List/filter/bulk-action/edit patterns and data-provider separation (patterns only; we do not adopt Material UI)
- Why suitable: Mature CRUD behaviour for our many record screens

### xyflow (React Flow)
- URL: https://github.com/xyflow/xyflow
- Stack: React, TypeScript
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/xyflow/xyflow/HEAD/LICENSE (last push 2026-12-23)
- Reuse: Custom nodes, labelled edges, handles, connection validation, controls
- Why suitable: The sequence canvas (FR-SEQ-02, FR-SEQ-03)

### Recharts
- URL: https://github.com/recharts/recharts
- Stack: React, SVG
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/recharts/recharts/HEAD/LICENSE (last push 2026-12-25)
- Reuse: BarChart, LineChart, ComposedChart, Tooltip, accessibility layer
- Why suitable: Analytics and deliverability charts

### Astryx (adopted 2026-12-25 at the owner's request)
- URL: https://github.com/meta/astryx
- Licence: MIT. Verified 2026-12-25 from the GitHub repository licence field and the npm package metadata (version 0.7.35, published by the Astryx team accounts). The project calls itself Beta, so versions are pinned.
- Reuse: AppShell, SideNav, MobileNav, Button, Badge, Card, Avatar, ProgressBar, Skeleton and the seven themes. Forms, dialogs, menus, tabs and data tables stay on native/Radix controls styled with Astryx tokens.
- Themes: Neutral (default), Stone, Matcha, Butter, Chocolate, Y2k and Gothic, picked in the top bar. This replaces the palette and type choices in section B.
- Dev-only advisory: `npm audit` reports 4 high findings in the CLI's `linkedom` dependency; `npm audit --omit=dev` is clean.

### Motion
- URL: https://github.com/motiondivision/motion
- Stack: TypeScript, React
- Licence: MIT
- Verified: 2026-12-25, https://raw.githubusercontent.com/motiondivision/motion/HEAD/LICENSE.md (last push 2026-12-25)
- Reuse: `LazyMotion`, `AnimatePresence` for drawer/dialog exit, one ribbon path draw, reduced-motion config
- Why suitable: Small, controlled motion in response to user actions

**CRM and sales interfaces (design study)**

### Atomic CRM
- URL: https://github.com/marmelab/atomic-crm
- Stack: React, TypeScript, shadcn/ui, react-admin core, Supabase
- Licence: MIT (code may be adapted)
- Verified: 2026-12-25, https://raw.githubusercontent.com/marmelab/atomic-crm/HEAD/LICENSE.md (last push 2026-12-23)
- Reuse: Deal kanban, contact timeline, task list, CSV import flow
- Why suitable: Closest stack and domain; we replace its data layer with our API

### shadcn-admin
- URL: https://github.com/satnaing/shadcn-admin
- Stack: React, Vite, TypeScript, shadcn/ui
- Licence: MIT (code may be adapted)
- Verified: 2026-12-25, https://raw.githubusercontent.com/satnaing/shadcn-admin/HEAD/LICENSE (last push 2026-12-24)
- Reuse: Sidebar shell, mobile drawer, command menu, settings layout, data table toolbar
- Why suitable: Same build stack; take shell mechanics, not its dashboard card grid

### Twenty
- URL: https://github.com/twentyhq/twenty
- Stack: React, TypeScript, NestJS
- Licence: Mixed. Mostly AGPL-3.0 (with an application exception); some files are Enterprise commercial; some packages, including `twenty-ui`, are MIT. **INSPIRATION ONLY: no code copying**
- Verified: 2026-12-25, https://raw.githubusercontent.com/twentyhq/twenty/HEAD/LICENSE (last push 2026-12-25)
- Reuse: Record page layout, table/kanban view switching, inline editing
- Why suitable: Current CRM information design. We copy nothing, including the MIT parts, to keep provenance simple

### Frappe CRM
- URL: https://github.com/frappe/crm
- Stack: Vue (frappe-ui), Python (Frappe)
- Licence: AGPL-3.0. **INSPIRATION ONLY: no code copying**
- Verified: 2026-12-25, https://raw.githubusercontent.com/frappe/crm/HEAD/LICENSE (last push 2026-12-25)
- Reuse: Lead/deal detail side panel, activity tabs, pipeline view
- Why suitable: Compact, operational sales layout

### Chatwoot
- URL: https://github.com/chatwoot/chatwoot
- Stack: Ruby on Rails, Vue
- Licence: Mixed: MIT Expat outside `enterprise/`; `enterprise/` has its own licence. **Treated as inspiration only** (Vue code, and mixed licence)
- Verified: 2026-12-25, https://raw.githubusercontent.com/chatwoot/chatwoot/HEAD/LICENSE (last push 2026-12-25)
- Reuse: Three-pane inbox, assignment, canned replies, conversation filters
- Why suitable: Best reference for the unified inbox

## A. Frontend technology stack

The frontend is a single-page application in `frontend/`. Each entry gives What, Why, Responsibility and Integration.

### Framework: React
- What: Component-based UI library
- Why: Blueprint 5.1; large ecosystem
- Responsibility: Renders every screen
- Integrates: Mounted by Vite entry `src/main.tsx` inside query, router and error-boundary providers

### Language: TypeScript (strict)
- What: Typed JavaScript
- Why: Catches contract drift before runtime
- Responsibility: Types for API data, forms, permissions
- Integrates: Types generated from `/api/v1/openapi.json`; `tsc --noEmit` in CI

### Build: Vite
- What: Dev server and bundler
- Why: Fast builds, code splitting
- Responsibility: Dev, production bundle, env config
- Integrates: Proxies `/api` to Django in development (same origin); static output served by Nginx

### Styling: Tailwind CSS
- What: Utility CSS with design tokens
- Why: Consistency without ad hoc CSS
- Responsibility: Tokens, layout, breakpoints
- Integrates: CSS variables from section B mapped into the Tailwind theme; used by shadcn components

### Components: shadcn/ui
- What: Copyable component source
- Why: Full control of look
- Responsibility: Shared primitives
- Integrates: Lives in `src/components/ui/`, imported by feature folders

### Components: Radix primitives
- What: Unstyled accessible behaviour
- Why: Focus and keyboard correctness
- Responsibility: Dialogs, menus, popovers, tabs
- Integrates: Underlies shadcn components

### Components: lucide-react
- What: SVG icon set
- Why: One icon style, no emoji
- Responsibility: Navigation and action icons
- Integrates: Imported per icon; decorative icons are `aria-hidden`, icon buttons are labelled

### Components: cmdk
- What: Command menu primitive
- Why: Fast keyboard navigation
- Responsibility: Global search (Ctrl+K)
- Integrates: Opens from the top bar; queries list endpoints with `q`

### Components: Sonner
- What: Toast notifications
- Why: Non-blocking action feedback
- Responsibility: Success, failure, undo messages
- Integrates: One root toaster; mutations call it; field errors stay inline

### Fonts: @fontsource Source Serif 4 and IBM Plex Sans
- What: Self-hosted web fonts
- Why: UI contract; no third-party font requests
- Responsibility: Typography
- Integrates: Imported in `main.tsx`, referenced by theme tokens

### State (server): TanStack Query
- What: Server-state cache
- Why: Caching, retries, invalidation
- Responsibility: All API reads and writes
- Integrates: Keys start with `['ws', workspaceId, ...]`; cache is cleared on workspace switch and logout

### State (client): Zustand
- What: Small client store
- Why: Blueprint 5.1 limits it to transient UI
- Responsibility: Row selection, sidebar/panel state, unsaved canvas state
- Integrates: Never duplicates server records; reset on workspace change

### URL state: React Router search params
- What: Filters in the address bar
- Why: Shareable and back-button safe
- Responsibility: `page`, `q`, filters, `ordering`, tab
- Integrates: Feed Query keys and API parameters

### Forms: React Hook Form
- What: Form state library
- Why: Few re-renders, field arrays
- Responsibility: Every form and wizard step
- Integrates: Wraps shadcn inputs; server field errors mapped with `setError`

### Validation: Zod
- What: Schema validation
- Why: Typed, reusable rules
- Responsibility: Client validation and URL-param parsing
- Integrates: `zodResolver`; server validates again and remains authoritative

### Routing: React Router
- What: Client routing with nested layouts
- Why: Workspace-segmented URLs
- Responsibility: Public, app and platform-admin trees; lazy routes
- Integrates: `/app/w/:workspaceId/*` layout loads membership; guards redirect or show 403

### API integration: fetch wrapper with openapi-typescript
- What: Thin typed HTTP client plus type generator
- Why: No hand-written contract types
- Responsibility: Base URL, envelope `{data,meta}`, error `{error:{code,message,request_id}}`, CSRF header, idempotency key, `Retry-After`
- Integrates: Feature `api.ts` files call it inside Query hooks

### Authentication: Django session cookie and CSRF token
- What: Server session; no token in browser storage
- Why: Limits token theft by script
- Responsibility: Login state, expiry, role-aware UI
- Integrates: `GET /auth/csrf`, `credentials: 'include'`, `X-CSRFToken` on writes; `useMe()` from `/auth/me`; 401 clears cache and goes to `/login?next=` (internal paths only); TOTP step when required

### Permissions: Local permission helper (`usePermission`)
- What: Role-to-code map mirroring `shared/permissions.py`
- Why: UX rule 5.4: show what a role cannot do
- Responsibility: Disable or hide actions with an explanation
- Integrates: Role from membership; the API still enforces every check

### Tables: TanStack Table
- What: Headless data grid
- Why: Server-driven sorting and filtering
- Responsibility: All record grids
- Integrates: Columns per feature; state synced to URL

### Virtualisation: TanStack Virtual
- What: List virtualiser
- Why: 10k-row view target
- Responsibility: Renders only visible rows
- Integrates: Wraps the table body; pages still come from the server

### Charts: Recharts
- What: React SVG charts
- Why: Declarative and sufficient
- Responsibility: Funnel, daily series, breakdowns
- Integrates: Fed by analytics queries; every chart has a data-table alternative

### Canvas: @xyflow/react
- What: Node-and-edge editor
- Why: Visual sequences with branches
- Responsibility: Edit and validate sequence graph
- Integrates: Serialises to `Sequence.graph`; server `validate` is authoritative

### Drag and drop: dnd-kit
- What: Accessible drag library
- Why: Kanban with keyboard support
- Responsibility: Deal moves and step reordering
- Integrates: Optimistic `PATCH /deals/{id}/stage`; a 'Move to stage' menu is the non-drag path

### Motion: Motion
- What: Animation library
- Why: Exit transitions and the one ribbon draw
- Responsibility: 150 to 200 ms responses to user actions
- Integrates: `MotionConfig reducedMotion='user'`

### Dates: date-fns with Intl
- What: Date formatting
- Why: Workspace timezone display
- Responsibility: Schedules, timelines
- Integrates: Uses `workspace.timezone`; API sends ISO-8601

### Security: React escaping (plain text for email bodies)
- What: Default output encoding
- Why: Email, web and LLM text is untrusted
- Responsibility: No `dangerouslySetInnerHTML` for external content
- Integrates: Applies to inbox, sources, AI output; Nginx sets CSP

### Utilities: clsx, tailwind-merge, class-variance-authority
- What: Class-name helpers
- Why: Predictable component variants
- Responsibility: Variant styling
- Integrates: Used by `components/ui`

### Testing: Vitest, Testing Library, Playwright
- What: Unit, component and browser tests
- Why: Blueprint 5.1
- Responsibility: Permissions, forms, core journey, responsive and a11y checks
- Integrates: Run in CI with pytest; Playwright drives the sandbox providers

### Folder layout and data flow
`src/app/` (providers, router, shells), `src/components/ui/` (primitives), `src/components/` (DataTable, PageHeader, PipelineRibbon, EmptyState, ErrorState, ConfirmDialog, Timeline), `src/features/<name>/` (`api.ts`, `components/`, `pages/`, `schemas.ts`), `src/lib/` (client, permissions, format). Flow: page, feature hook, Query, client, Django; mutation success invalidates the affected keys. A feature never imports another feature's internals. Long jobs (ICP generation, enrichment, strategist) are polled with `refetchInterval` until a terminal status.

## B. UI/UX design system

Character: an operations desk for sales teams; calm, precise, classic.

| Token | Value | Use |
|---|---|---|
| paper | #F6F7F9 | page background |
| surface | #FFFFFF | panels, tables |
| ink | #142038 | text |
| muted | #5B6577 | secondary text |
| line | #DCE1E9 | borders, dividers |
| accent | #0E6A70 | actions and links only |
| navy | #13203A | sidebar |
| warning | #A86A0F | warnings |
| danger | #B42318 | destructive, errors |
| success | #1D7A4C | success |

- Type: headings Source Serif 4; UI IBM Plex Sans; tabular numerals for data. Scale 12, 14 (body), 16, 20, 24, 30 px.
- Spacing on a 4 px grid (4, 8, 12, 16, 24, 32). Radius 4 px controls, 8 px panels. Borders over shadows; overlays get one soft shadow.
- Signature: pipeline ribbon (ICP, Leads, Verified, Contacted, Replied, Deals) with live counts, each a link to the filtered list.
- Forbidden: neon, gradients, glows, glassmorphism, all-caps eyebrow labels, emoji, card grids of identical boxes, decorative animation, generic filler dashboards.
- Motion (revised 2026-12-25 at the owner's request for a livelier product): motion shows what arrived, changed or was pressed. Pages, rows and figures arrive once (200 to 700 ms), buttons press, charts draw once, a deal moved to Won gets one short burst, and the sign-in screens show leads travelling the pipeline. Everything stops under `prefers-reduced-motion`.
- Themes: light and dark share the same token roles in `styles.css`; the choice follows the system until changed in the top bar. Still no neon, glows or decorative gradients.
- Copy: sentence case, plain verbs ("Schedule campaign"). Errors say what happened and what to do, with the request ID.

### Responsive
| Width | Shell | Content |
|---|---|---|
| 1280 px and up | fixed 240 px sidebar, top bar | multi-column; no horizontal page scroll; wide tables scroll inside their own region with a sticky first column |
| 768 to 1279 px | collapsible icon rail | two panes become list then detail; drawers overlay |
| 375 to 767 px | top bar with menu drawer | single column; tables become labelled row lists; ribbon stacks vertically; kanban shows one stage with a selector; dialogs become full-screen sheets; canvas offers an ordered step list editor |

Touch targets are at least 44 px on touch layouts.

### Accessibility (WCAG 2.1 AA)
Semantic landmarks and one `h1` per page; skip link; visible 2 px accent focus ring (white on navy); logical focus order; dialogs trap and restore focus; every input has a label and `aria-describedby` errors; status shown with text and icon, never colour alone; contrast at least 4.5:1 for text and 3:1 for controls (verify, especially warning on paper); live region for async results; keyboard alternative for drag and canvas actions; charts have table views.

### Consistent states and interaction
- Page anatomy: title, one primary action, filter toolbar, content, pagination.
- Loading: skeleton matching the layout. Empty: one sentence plus the next action. Error: message, retry, request ID. Forbidden: role needed. Not found: no hint about other tenants.
- Irreversible or costly actions (delete, paid enrichment, campaign send, autonomous AI write) show consequence, scope, estimate and confirmation (blueprint 5.4).
- Active workspace name and role badge are always visible. Secrets are shown once or masked. Sandbox data carries a "Sandbox" label. Open rate is marked "directional".

### Shell and navigation
Sidebar groups: Workspace (Overview), Prospecting (ICPs, Companies, Contacts, Leads, Lists, Import), Data (Enrichment), Campaigns (Campaigns, Templates), Conversations (Inbox, Review), CRM (Pipeline, Tasks), Insights (Deliverability, Analytics, Strategist), Settings. Platform admin is a separate shell.

## C. Screens, forms and modals

Conventions for every entry:
- Paths are relative to `/api/v1/workspaces/{id}/`; a leading `/` means relative to `/api/v1`.
- `+` marks an endpoint that is not in blueprint 7.2: a CRUD or list addition required by the screen (CONTRACTS, "Endpoints") or one defined in appendix E or existing URL files. Paths marked `+` are proposals until the OpenAPI schema is frozen.
- Roles: All = owner, admin, member, viewer. Member+ = owner, admin, member. Admin+ = owner, admin. Permission codes are from `shared/permissions.py`.
- Tables are `db_table` names from `backend/apps/*/models.py`.

### Public and account access

#### C01. Sign up (`/register`)
1. Name: Sign up (`/register`)
2. Purpose: Create identity (FR-WS-01)
3. Roles: Visitor
4. Components: Form, password rules list
5. Shows: Name, email, password requirements
6. Interactions: Inline validation; show/hide password
7. Actions: Register; go to verify notice
8. API integration: Mutation; handles 409 and 429
9. Endpoints: `POST /auth/register`, `GET /auth/csrf` +
10. Tables: app_user, one_time_token

#### C02. Verify email (`/verify-email`)
1. Name: Verify email (`/verify-email`)
2. Purpose: Activate account (FR-WS-01)
3. Roles: Visitor
4. Components: Status panel, resend form
5. Shows: Pending, success, expired
6. Interactions: Token read from link once, then removed from the URL
7. Actions: Verify; resend
8. API integration: Mutation on load; resend mutation
9. Endpoints: `POST /auth/verify-email`, `POST /auth/resend-verification` +
10. Tables: app_user, one_time_token

#### C03. Login (`/login`)
1. Name: Login (`/login`)
2. Purpose: Authenticate; lockout feedback (FR-WS-02, FR-WS-10)
3. Roles: Visitor
4. Components: Form, TOTP code step, alert
5. Shows: Generic error, lockout wait time
6. Interactions: Enter submits; focus moves to error
7. Actions: Log in; go to reset
8. API integration: Mutation then refetch `me`; 429 shows Retry-After
9. Endpoints: `POST /auth/login`, `GET /auth/me` +
10. Tables: app_user

#### C04. Forgot password (`/forgot-password`)
1. Name: Forgot password (`/forgot-password`)
2. Purpose: Request reset (FR-WS-09)
3. Roles: Visitor
4. Components: Email form
5. Shows: Same confirmation whether or not the account exists
6. Interactions: Submit
7. Actions: Send link
8. API integration: Mutation
9. Endpoints: `POST /auth/password-reset`
10. Tables: app_user, one_time_token

#### C05. Reset password (`/reset-password`)
1. Name: Reset password (`/reset-password`)
2. Purpose: Set new password
3. Roles: Visitor with token
4. Components: Form
5. Shows: Rules, expired-link state
6. Interactions: Confirm field
7. Actions: Save; go to login
8. API integration: Mutation
9. Endpoints: `POST /auth/password-reset/confirm` +
10. Tables: app_user, one_time_token

#### C06. Accept invitation (`/invite/:token`)
1. Name: Accept invitation (`/invite/:token`)
2. Purpose: Join a workspace (FR-WS-05)
3. Roles: Invitee
4. Components: Invitation summary, login/register links
5. Shows: Workspace, role, inviter, expiry, mismatched-email warning
6. Interactions: Sign in as invited email
7. Actions: Accept
8. API integration: Lookup query; accept mutation
9. Endpoints: `GET /invitations/{token}` +, `POST /invitations/{token}/accept` +
10. Tables: workspace_invitation, workspace_membership, workspace, app_user

#### C07. Unsubscribe page (served at public link)
1. Name: Unsubscribe page (served at public link)
2. Purpose: Opt out without login (FR-CMP-02, FR-CMP-03)
3. Roles: Recipient
4. Components: Confirmation form, result message
5. Shows: Masked address, sender identity
6. Interactions: One button; works without the SPA (RFC 8058 one-click POST)
7. Actions: Unsubscribe
8. API integration: Minimal page over the public API; not an app route
9. Endpoints: `GET/POST /public/unsubscribe/{token}` +
10. Tables: suppression_entry, contact, campaign_enrollment, send_job

### Workspace setup and administration

#### C08. Create workspace / onboarding (`/onboarding`)
1. Name: Create workspace / onboarding (`/onboarding`)
2. Purpose: First or additional workspace (FR-WS-03, E.1)
3. Roles: Verified user
4. Components: Form: name, website, type, timezone
5. Shows: Result: you are Owner
6. Interactions: Single submit, double-submit disabled
7. Actions: Create and enter
8. API integration: Mutation; invalidate workspace list
9. Endpoints: `GET/POST /workspaces`
10. Tables: account, account_membership, workspace, workspace_membership

#### C09. Workspace switcher (top-bar popover)
1. Name: Workspace switcher (top-bar popover)
2. Purpose: Change context (FR-WS-13)
3. Roles: All
4. Components: Searchable list, role badges, create link
5. Shows: Accessible workspaces, role, active
6. Interactions: Keyboard search; recent first (stored locally, IDs only)
7. Actions: Switch; create
8. API integration: Query; switch mutation clears the cache
9. Endpoints: `GET /workspaces`, `POST switch-context`
10. Tables: workspace, workspace_membership

#### C10. Overview (`overview`)
1. Name: Overview (`overview`)
2. Purpose: What needs attention now
3. Roles: All, actions filtered by role
4. Components: Pipeline ribbon, onboarding checklist, next-actions list, setup warnings, campaign table
5. Shows: Live funnel counts, mailbox problems, unread and review counts, usage
6. Interactions: Ribbon segments link to filtered lists; dismiss checklist
7. Actions: Jump to create ICP, connect mailbox, import leads
8. API integration: Parallel queries; analytics cached
9. Endpoints: `GET analytics/funnel`, `GET analytics/campaigns`, `GET overview` +, `GET usage`
10. Tables: lead, company, icp, mailbox, campaign, email_thread, deal, send_job, usage_ledger_entry, dashboard_layout

#### C11. Notifications panel
1. Name: Notifications panel
2. Purpose: Cap, health and job notices (FR-ENR-08)
3. Roles: All
4. Components: Popover list
5. Shows: Title, body, time, unread
6. Interactions: Open link; mark read
7. Actions: Mark read
8. API integration: Polled query
9. Endpoints: `GET notifications`, `POST notifications` + (mark read)
10. Tables: notification

#### C12. Command search (modal)
1. Name: Command search (modal)
2. Purpose: Jump to records and screens
3. Roles: All, permission-filtered
4. Components: Command dialog
5. Shows: Pages, companies, contacts, leads
6. Interactions: Ctrl+K, arrows, Enter
7. Actions: Navigate
8. API integration: Debounced queries with `q`
9. Endpoints: `GET leads`, `GET companies/search`, `GET contacts` +
10. Tables: lead, company, contact

#### C13. Workspace settings (`settings/workspace`)
1. Name: Workspace settings (`settings/workspace`)
2. Purpose: Profile and defaults (FR-WS-11, FR-WS-12)
3. Roles: Admin+ (`workspace.configure`)
4. Components: Sectioned form, send-window editor
5. Shows: Name, website, timezone, send window, sender identity, postal address, retention days, session idle minutes
6. Interactions: Dirty-state guard
7. Actions: Save
8. API integration: Query and patch
9. Endpoints: `GET/PATCH /workspaces/{id}`
10. Tables: workspace

#### C14. Delete workspace dialog
1. Name: Delete workspace dialog
2. Purpose: Guarded removal
3. Roles: Owner (`workspace.delete`)
4. Components: AlertDialog, type-name confirmation
5. Shows: Scope and consequences
6. Interactions: Button enabled on exact name
7. Actions: Delete
8. API integration: Mutation; leave workspace route
9. Endpoints: `DELETE /workspaces/{id}` +
10. Tables: workspace

#### C15. Account security (`settings/security`)
1. Name: Account security (`settings/security`)
2. Purpose: Password and 2FA (FR-WS-10)
3. Roles: Any user, own account
4. Components: Password form, TOTP setup dialog with secret and QR data
5. Shows: 2FA status
6. Interactions: Code confirmation
7. Actions: Change password; enable or disable 2FA
8. API integration: Mutations; secret kept only in component state
9. Endpoints: `POST /auth/password-change`, `POST /auth/totp/setup`, `/auth/totp/enable`, `/auth/totp/disable`, `POST /auth/logout` (all marked + except logout)
10. Tables: app_user

#### C16. Members and invitations (`settings/members`)
1. Name: Members and invitations (`settings/members`)
2. Purpose: Manage team (FR-WS-04, FR-WS-05)
3. Roles: All read; Admin+ manage; owner changes Owner only
4. Components: Member table, pending invites table
5. Shows: Name, email, role, status, expiry
6. Interactions: Row menu
7. Actions: Invite, change role, revoke, remove
8. API integration: Queries and mutations; 409 on last owner
9. Endpoints: `GET members`, `PATCH/DELETE members/{id}`, `GET members/invitations` +, `DELETE members/invitations/{id}` +
10. Tables: workspace_membership, workspace_invitation, app_user

#### C17. Invite member / change role / remove (modals)
1. Name: Invite member / change role / remove (modals)
2. Purpose: Confirm membership changes (E.2)
3. Roles: Admin+ (`members.manage`)
4. Components: Dialog with email and role select; AlertDialog
5. Shows: Role meanings, affected person
6. Interactions: Validate email
7. Actions: Send invite; confirm change
8. API integration: Mutations; invalidate members
9. Endpoints: `POST members/invitations`, `PATCH/DELETE members/{id}`
10. Tables: workspace_invitation, workspace_membership, audit_event

#### C18. Audit log (`settings/audit`)
1. Name: Audit log (`settings/audit`)
2. Purpose: Trace actions (FR-WS-06, FR-WS-14, FR-CMP-09)
3. Roles: Admin+ read; Owner export
4. Components: Table, filters, metadata drawer
5. Shows: Actor, action, target, time
6. Interactions: Filter by actor, action, date
7. Actions: Export CSV
8. API integration: Paginated query; file download
9. Endpoints: `GET audit`, `GET audit/export` +
10. Tables: audit_event

#### C19. Usage and billing (`settings/billing`)
1. Name: Usage and billing (`settings/billing`)
2. Purpose: Caps and plan (FR-WS-07, FR-BIL-01 to 04)
3. Roles: Admin+ read (`billing.read`); Owner change
4. Components: Usage meters with numbers, plan comparison table
5. Shows: Emails, enrichment spend, AI tokens against limits
6. Interactions: Choose plan
7. Actions: Start sandbox checkout
8. API integration: Queries; idempotent mutation
9. Endpoints: `GET plans/usage`, `GET usage`, `GET plans` +, `POST checkout/sandbox`
10. Tables: plan, workspace_entitlement, usage_ledger_entry, checkout_session

#### C20. Sandbox checkout dialog
1. Name: Sandbox checkout dialog
2. Purpose: Change plan with no live charge (FR-BIL-02)
3. Roles: Owner (`billing.manage`)
4. Components: Dialog, sandbox banner
5. Shows: Current and new limits, price
6. Interactions: No card fields
7. Actions: Confirm
8. API integration: Mutation with idempotency key
9. Endpoints: `POST checkout/sandbox`
10. Tables: checkout_session, plan, workspace_entitlement

### Prospecting

#### C21. ICP list (`icps`)
1. Name: ICP list (`icps`)
2. Purpose: Manage profiles (FR-ICP-03)
3. Roles: All read; Member+ write
4. Components: Table
5. Shows: Name, source, status, current version
6. Interactions: Search, sort
7. Actions: New, open, delete
8. API integration: Paginated query
9. Endpoints: `GET icps` +, `DELETE icps/{id}`
10. Tables: icp, icp_version

#### C22. ICP builder (`icps/new`)
1. Name: ICP builder (`icps/new`)
2. Purpose: AI or manual draft (FR-ICP-01, 02; E.3)
3. Roles: Member+ (`icp.write`)
4. Components: Mode tabs, form, seed company picker, job progress, attribute editor with rationale and source list
5. Shows: Draft attributes, rationale, sources, confidence, warnings
6. Interactions: At least one of URL, description, seeds; edit any field
7. Actions: Generate, edit, save
8. API integration: Generate then poll job; website text rendered as plain text
9. Endpoints: `POST icps/generate`, `GET icp-jobs/{id}` +, `POST icps`
10. Tables: icp, icp_job, icp_source, icp_version, icp_seed_account

#### C23. ICP detail and version compare (`icps/:id`)
1. Name: ICP detail and version compare (`icps/:id`)
2. Purpose: View criteria and history; rerun (FR-ICP-07, 08)
3. Roles: All; Member+ write
4. Components: Criteria table, weights, version list, two-column diff
5. Shows: Attributes, rationale, weights, model, author
6. Interactions: Pick two versions
7. Actions: Edit (new version), score companies, regenerate
8. API integration: Queries; save creates version
9. Endpoints: `GET/PATCH icps/{id}`, `GET icps/{id}/versions`, `POST icps/{id}/score`
10. Tables: icp, icp_version, icp_source, company_fit_score

#### C24. Company search (`companies`)
1. Name: Company search (`companies`)
2. Purpose: Filter and rank (FR-ICP-04 to 07)
3. Roles: All; Member+ write
4. Components: Filter bar, virtualised table, selection bar, score breakdown popover
5. Shows: Firmographics, fit score and contributions
6. Interactions: Server filter, sort, multi-select
7. Actions: Find lookalikes, score, add to list, import
8. API integration: URL-state queries; mutations
9. Endpoints: `GET companies/search`, `POST lookalikes`, `POST companies/import`
10. Tables: company, company_fit_score, icp_version

#### C25. Company create/edit (drawer)
1. Name: Company create/edit (drawer)
2. Purpose: CRUD (FR-DAT-01)
3. Roles: Member+
4. Components: Sheet form, custom fields
5. Shows: Record fields
6. Interactions: Zod validation; duplicate domain handling
7. Actions: Save, delete
8. API integration: Mutations; 409 offers opening existing
9. Endpoints: `POST companies` +, `PATCH/DELETE companies/{id}` +
10. Tables: company, custom_field_definition, field_provenance

#### C26. Company detail (`companies/:id`)
1. Name: Company detail (`companies/:id`)
2. Purpose: 360 view (FR-DAT-05, FR-CRM-05, 07)
3. Roles: All; Member+ write
4. Components: Header, tabs: profile, contacts, deals, timeline, notes
5. Shows: Attributes, provenance, fit, related records
6. Interactions: Tab in URL
7. Actions: Edit, add contact/deal/note/task
8. API integration: Parallel queries
9. Endpoints: `GET companies/{id}`, `GET timeline/company/{id}`, `GET/POST notes` +
10. Tables: company, field_provenance, contact, deal, activity, note

#### C27. Contacts list (`contacts`)
1. Name: Contacts list (`contacts`)
2. Purpose: Manage people (FR-DAT-01)
3. Roles: All; Member+ write
4. Components: Table, filters
5. Shows: Name, title, company, email status
6. Interactions: Search, select
7. Actions: Add, open, export
8. API integration: Paginated query
9. Endpoints: `GET contacts` +, `GET contacts/export` +
10. Tables: contact, company

#### C28. Contact create/edit (drawer)
1. Name: Contact create/edit (drawer)
2. Purpose: CRUD and lawful basis (FR-CMP-05)
3. Roles: Member+
4. Components: Sheet form
5. Shows: Identity, company, basis, consent source
6. Interactions: Validation
7. Actions: Save, delete
8. API integration: Mutations
9. Endpoints: `POST contacts` +, `PATCH/DELETE contacts/{id}` +
10. Tables: contact, company

#### C29. Contact detail (`contacts/:id`)
1. Name: Contact detail (`contacts/:id`)
2. Purpose: Profile, provenance, consent, timeline (FR-CHN-01, 07; FR-INB-06)
3. Roles: All; Member+ write
4. Components: Tabs, consent table, timeline
5. Shows: Attributes, confidence, channel consent, suppression state
6. Interactions: Toggle consent with source
7. Actions: Edit, set consent, unsubscribe, send SMS, add task
8. API integration: Queries and mutations
9. Endpoints: `GET contacts/{id}` +, `POST contacts/{id}/consent`, `POST contacts/{id}/unsubscribe`, `GET timeline/contact/{id}`
10. Tables: contact, field_provenance, contact_channel_consent, activity, note, suppression_entry

#### C30. Send SMS (modal)
1. Name: Send SMS (modal)
2. Purpose: Consented SMS (FR-CHN-02, 03)
3. Roles: Member+ (`channels.write`)
4. Components: Dialog, character count
5. Shows: Consent state, number
6. Interactions: Disabled without consent
7. Actions: Send
8. API integration: Idempotent mutation; 422 reason shown
9. Endpoints: `POST sms/send`
10. Tables: sms_message, contact_channel_consent

#### C31. Leads list (`leads`)
1. Name: Leads list (`leads`)
2. Purpose: Work the pipeline (FR-DAT-07, 08, 09; FR-CRM-08)
3. Roles: All; Member+ write; Admin+ delete
4. Components: Virtualised table, status filters, bulk bar
5. Shows: Contact, company, status, fit/engagement score, owner, tags
6. Interactions: Server pagination, column choice
7. Actions: Change status, tag, move, assign, export
8. API integration: URL-state query; optimistic status
9. Endpoints: `GET leads`, `GET leads/export` +, `POST leads/bulk-actions` +
10. Tables: lead, contact, company

#### C32. Lead create/edit and detail (drawer)
1. Name: Lead create/edit and detail (drawer)
2. Purpose: CRUD and score explanation
3. Roles: Member+; viewer read
4. Components: Sheet form, score breakdown
5. Shows: Status, scores, ICP version, source
6. Interactions: Edit inline
7. Actions: Save, delete
8. API integration: Query and mutations
9. Endpoints: `POST leads`, `GET/PATCH/DELETE leads/{id}`
10. Tables: lead, contact, company, icp_version

#### C33. Merge duplicates (modal)
1. Name: Merge duplicates (modal)
2. Purpose: Resolve duplicates (FR-DAT-04)
3. Roles: Member+
4. Components: Side-by-side field chooser
5. Shows: Both records and provenance
6. Interactions: Pick winner per field
7. Actions: Merge
8. API integration: Mutation; invalidate lists
9. Endpoints: `GET leads/duplicates` +, `POST leads/merge`
10. Tables: lead, contact, company, field_provenance

#### C34. Bulk action / delete confirm (modal)
1. Name: Bulk action / delete confirm (modal)
2. Purpose: Guard bulk changes (FR-DAT-08)
3. Roles: Member+; delete Admin+ (`leads.delete`)
4. Components: AlertDialog
5. Shows: Count and consequence
6. Interactions: Confirm
7. Actions: Apply
8. API integration: Mutation with per-row results
9. Endpoints: `POST lists/{id}/bulk-actions`, `POST leads/bulk-actions` +, `DELETE leads/{id}`
10. Tables: lead, lead_list_item, audit_event

#### C35. Lead lists (`lists`)
1. Name: Lead lists (`lists`)
2. Purpose: Static and dynamic lists (FR-DAT-06)
3. Roles: All; Member+ write
4. Components: Table
5. Shows: Name, type, size, purchased flag
6. Interactions: Search
7. Actions: Create, open, delete
8. API integration: Query
9. Endpoints: `GET lists`, `DELETE lists/{id}`
10. Tables: lead_list, lead_list_item

#### C36. Create/edit list (modal)
1. Name: Create/edit list (modal)
2. Purpose: Define list or saved filter (FR-CMP-08)
3. Roles: Member+ (`lists.write`)
4. Components: Dialog, type radio, filter builder
5. Shows: Match preview count
6. Interactions: Add filter rows; declare bought/scraped
7. Actions: Save
8. API integration: Mutation
9. Endpoints: `POST lists`, `PATCH lists/{id}`
10. Tables: lead_list

#### C37. List detail (`lists/:id`)
1. Name: List detail (`lists/:id`)
2. Purpose: Members and bulk actions
3. Roles: All; Member+ write
4. Components: Table, selection bar
5. Shows: Members, filter summary
6. Interactions: Select
7. Actions: Remove, tag, export, enrich, start campaign
8. API integration: Queries and mutations
9. Endpoints: `GET lists/{id}` +, `POST lists/{id}/bulk-actions`, `GET lists/{id}/export` +
10. Tables: lead_list, lead_list_item, lead

#### C38. CSV import wizard (`import`)
1. Name: CSV import wizard (`import`)
2. Purpose: Upload, map, preview, commit (FR-DAT-02 to 04; E.4)
3. Roles: Member+ (`leads.import`)
4. Components: Stepper, file drop with file button, mapping table, preview, error table
5. Shows: Valid, rejected, duplicate counts and row reasons
6. Interactions: Back/next; expired preview restarts
7. Actions: Preview, commit, download errors (formula-safe)
8. API integration: Multipart preview; commit with preview id
9. Endpoints: `POST leads/import/preview`, `POST leads/import/commit`
10. Tables: import_preview, lead, contact, company, field_provenance

#### C39. Import history (`import/history`)
1. Name: Import history (`import/history`)
2. Purpose: Past imports and row errors
3. Roles: Member+
4. Components: Table, error drawer
5. Shows: File, status, counts, result
6. Interactions: Open errors
7. Actions: Download errors
8. API integration: Query
9. Endpoints: `GET leads/imports` +
10. Tables: import_preview

### Data enrichment

#### C40. Enrichment grid (`enrichment`)
1. Name: Enrichment grid (`enrichment`)
2. Purpose: Columns and waterfall (FR-ENR-01, 02)
3. Roles: All read; Member+ run
4. Components: Virtualised grid, column headers, provider settings
5. Shows: Values, status, provider, confidence
6. Interactions: Select rows and fields
7. Actions: Add column, estimate
8. API integration: Queries; run status polling
9. Endpoints: `GET leads`, `GET/POST enrichment/columns` +, `GET enrichment/stats` +
10. Tables: enrichment_column, lead, contact, company, enrichment_result, field_provenance

#### C41. Add/edit column (modal)
1. Name: Add/edit column (modal)
2. Purpose: Formula, AI, HTTP or lookup column
3. Roles: Member+ (`enrichment.run`)
4. Components: Dialog, type select, config form
5. Shows: Sample output
6. Interactions: HTTP URLs validated server-side
7. Actions: Save, delete
8. API integration: Mutation
9. Endpoints: `POST enrichment/columns` +, `PATCH/DELETE enrichment/columns/{id}` +
10. Tables: enrichment_column

#### C42. Cost estimate and run confirm (modal)
1. Name: Cost estimate and run confirm (modal)
2. Purpose: Budget before paid calls (FR-ENR-03, 05, 06, 08; E.5)
3. Roles: Member+
4. Components: Dialog, provider mode, max spend, estimate table
5. Shows: Estimated cost (non-binding), cache hits, remaining cap
6. Interactions: Change mode re-estimates
7. Actions: Confirm run
8. API integration: Estimate then run with `estimate_id`, `confirm`
9. Endpoints: `POST enrichment/estimate`, `POST enrichment/runs`
10. Tables: enrichment_estimate, enrichment_run, enrichment_cache, usage_ledger_entry

#### C43. Enrichment run history (`enrichment/runs`)
1. Name: Enrichment run history (`enrichment/runs`)
2. Purpose: Find runs
3. Roles: All
4. Components: Table
5. Shows: Status, progress, cost, author
6. Interactions: Filter
7. Actions: Open
8. API integration: Query
9. Endpoints: `GET enrichment/runs` +
10. Tables: enrichment_run

#### C44. Run detail (`enrichment/runs/:id`)
1. Name: Run detail (`enrichment/runs/:id`)
2. Purpose: Path, ledger, errors (FR-ENR-09)
3. Roles: All; Member+ cancel
4. Components: Progress bar, results table
5. Shows: Provider path, cost, verification status, partial errors
6. Interactions: Poll until done
7. Actions: Cancel
8. API integration: Polled query; cancel mutation
9. Endpoints: `GET enrichment/runs/{id}`, `POST enrichment/runs/{id}/cancel`
10. Tables: enrichment_run, enrichment_result, usage_ledger_entry

#### C45. Data quality dashboard (`enrichment/quality`)
1. Name: Data quality dashboard (`enrichment/quality`)
2. Purpose: Provider performance (FR-ENR-04, 07, 10)
3. Roles: All
4. Components: Stat line, provider table, bar chart
5. Shows: Cost per verified email, coverage, bounce, spend
6. Interactions: Period filter
7. Actions: Export
8. API integration: Cached query
9. Endpoints: `GET enrichment/stats` +
10. Tables: provider_stat, enrichment_result, contact

### Campaigns

#### C46. Campaign list (`campaigns`)
1. Name: Campaign list (`campaigns`)
2. Purpose: Track and control (FR-SND-08)
3. Roles: All; Member+ write
4. Components: Table with status
5. Shows: Sent, replied, bounced, pause reason
6. Interactions: Filter status
7. Actions: New, pause, resume
8. API integration: Query and mutations
9. Endpoints: `GET/POST campaigns`, `POST campaigns/{id}/pause`, `POST campaigns/{id}/resume` +
10. Tables: campaign, send_job

#### C47. Campaign wizard (`campaigns/new`, `:id/edit`)
1. Name: Campaign wizard (`campaigns/new`, `:id/edit`)
2. Purpose: Audience, mailboxes, steps, schedule (FR-SEQ-01; FR-MBX-09)
3. Roles: Member+ (`campaigns.write`)
4. Components: Stepper, pickers, schedule form
5. Shows: Audience size, mailbox health, timezone, tracking disclosure, cooldown
6. Interactions: Draft autosave
7. Actions: Save draft, continue
8. API integration: Draft create/patch
9. Endpoints: `POST campaigns`, `PATCH campaigns/{id}`, `GET lists`, `GET mailboxes` +
10. Tables: campaign, sequence, lead_list, mailbox, icp_version

#### C48. Sequence canvas (`campaigns/:id/sequence`)
1. Name: Sequence canvas (`campaigns/:id/sequence`)
2. Purpose: Nodes and branches (FR-SEQ-02, 03; FR-CHN-04 to 06)
3. Roles: Member+; viewer read
4. Components: Flow canvas, node palette, inspector, step list fallback
5. Shows: Email, wait, condition, SMS, LinkedIn and call task nodes; errors
6. Interactions: Add, connect, delete, undo local edits
7. Actions: Save, validate
8. API integration: Patch graph; server validation shown on nodes
9. Endpoints: `PATCH campaigns/{id}`, `POST campaigns/{id}/validate`
10. Tables: sequence, message_template, campaign

#### C49. Node editor (modal/panel)
1. Name: Node editor (modal/panel)
2. Purpose: Configure a step
3. Roles: Member+
4. Components: Sheet form
5. Shows: Subject/body, delay, condition, task title
6. Interactions: Insert allowed merge fields only
7. Actions: Apply
8. API integration: Local state saved with graph
9. Endpoints: `PATCH campaigns/{id}`
10. Tables: sequence, message_template

#### C50. Review and dry run (`campaigns/:id/review`)
1. Name: Review and dry run (`campaigns/:id/review`)
2. Purpose: Eligibility before send (FR-SEQ-06; FR-SND-04, 05)
3. Roles: Member+ (`campaigns.send`)
4. Components: Checklist, recipient table with block reasons, preview
5. Shows: Eligible and blocked counts, caps, domain auth, consent
6. Interactions: Per-contact preview
7. Actions: Validate, dry run
8. API integration: Mutations; 422 listed
9. Endpoints: `POST campaigns/{id}/validate`, `POST campaigns/{id}/dry-run`
10. Tables: campaign, campaign_enrollment, contact, suppression_entry, suppression_decision, mailbox, sending_domain

#### C51. Schedule / pause confirm (modals)
1. Name: Schedule / pause confirm (modals)
2. Purpose: Guard sending (E.6; FR-SND-01)
3. Roles: Member+
4. Components: AlertDialog
5. Shows: Recipient count, start, window, caps
6. Interactions: Explicit confirm; pause asks reason
7. Actions: Schedule, pause, resume
8. API integration: Idempotent mutations
9. Endpoints: `POST campaigns/{id}/schedule`, `/pause`, `/resume` +
10. Tables: campaign, campaign_enrollment, send_job

#### C52. Test send (modal)
1. Name: Test send (modal)
2. Purpose: Send to own addresses (FR-SEQ-11)
3. Roles: Member+
4. Components: Dialog, address select
5. Shows: Rendered message, sandbox note
6. Interactions: Only owned addresses
7. Actions: Send test
8. API integration: Mutation
9. Endpoints: `POST campaigns/{id}/test-send` +
10. Tables: campaign, mailbox, send_job

#### C53. Campaign detail (`campaigns/:id`)
1. Name: Campaign detail (`campaigns/:id`)
2. Purpose: Progress per recipient and variant (FR-SND-06, 09; FR-SEQ-08)
3. Roles: All; Member+ control
4. Components: Metrics table, chart, enrollment table
5. Shows: Status, step, block reasons, variants; opens directional
6. Interactions: Filter
7. Actions: Pause, resume, throttle
8. API integration: Queries
9. Endpoints: `GET campaigns/{id}` +, `GET analytics/campaigns`, `POST campaigns/{id}/throttle-or-pause`
10. Tables: campaign, campaign_enrollment, send_job, send_attempt, delivery_event

#### C54. Templates list (`templates`)
1. Name: Templates list (`templates`)
2. Purpose: Reuse content (FR-SEQ-05)
3. Roles: All; Member+ write
4. Components: Table
5. Shows: Name, subject, variant, spam score
6. Interactions: Search
7. Actions: New, duplicate, delete
8. API integration: Query
9. Endpoints: `GET/POST templates`, `DELETE templates/{id}` +
10. Tables: message_template

#### C55. Template editor and preview (`templates/:id`)
1. Name: Template editor and preview (`templates/:id`)
2. Purpose: Write, personalise, check (FR-SEQ-04, 06, 07, 09, 10; FR-DLV-06)
3. Roles: Member+
4. Components: Editor, merge-field menu, contact preview, claims panel
5. Shows: Missing fields, claim provenance, spam score
6. Interactions: Choose preview contact
7. Actions: Save, preview, draft with AI
8. API integration: Debounced preview; draft mutation
9. Endpoints: `POST templates`, `GET/PATCH templates/{id}` +, `POST templates/preview`, `POST copywriter/draft`
10. Tables: message_template, contact, company, field_provenance, ai_trace

### Conversations

#### C56. Unified inbox (`inbox`)
1. Name: Unified inbox (`inbox`)
2. Purpose: Threaded mail (FR-INB-01, 02, 07)
3. Roles: All; Member+ write
4. Components: Thread list, filters, search
5. Shows: Sender, subject, class, assignee, unread
6. Interactions: Keyboard up/down; filters in URL
7. Actions: Open, assign, snooze
8. API integration: Polled paginated query
9. Endpoints: `GET inbox/threads`
10. Tables: email_thread, email_message, contact, mailbox

#### C57. Thread detail and reply (`inbox/:threadId`)
1. Name: Thread detail and reply (`inbox/:threadId`)
2. Purpose: Read and reply in thread (FR-INB-05, 06, 08, 09)
3. Roles: All; Member+ (`inbox.write`)
4. Components: Message list, composer, contact panel
5. Shows: Plain-text bodies, headers, classification
6. Interactions: Canned reply insert; draft kept on error
7. Actions: Reply, assign, snooze, create deal/task
8. API integration: Idempotent reply mutation
9. Endpoints: `GET inbox/threads/{id}`, `POST threads/{id}/reply`, `POST threads/{id}/assign`, `POST threads/{id}/snooze` +
10. Tables: email_thread, email_message, reply_classification, canned_reply, activity

#### C58. Canned replies (modal)
1. Name: Canned replies (modal)
2. Purpose: Manage saved replies
3. Roles: Member+
4. Components: Dialog list and form
5. Shows: Name, body
6. Interactions: Edit
7. Actions: Create, update, delete
8. API integration: Mutations
9. Endpoints: `GET/POST inbox/canned-replies` +, `PATCH/DELETE inbox/canned-replies/{id}` +
10. Tables: canned_reply

#### C59. Reply review queue (`review`)
1. Name: Reply review queue (`review`)
2. Purpose: Human check of uncertain replies (FR-INB-03, 04)
3. Roles: Member+ (`inbox.review`)
4. Components: Queue list, message, label radios
5. Shows: Predicted class, confidence, model
6. Interactions: Number keys pick one of seven classes
7. Actions: Approve, correct
8. API integration: Mutation then next item
9. Endpoints: `GET inbox/threads?needs_review=true`, `POST threads/{id}/classify-review`
10. Tables: email_thread, email_message, reply_classification

### CRM

#### C60. Pipeline (`pipeline`)
1. Name: Pipeline (`pipeline`)
2. Purpose: Kanban and list (FR-CRM-01, 03, 09, 10)
3. Roles: All; Member+ write
4. Components: Ribbon, board/table switch, filters
5. Shows: Stages, deals, totals, weighted forecast
6. Interactions: Drag or menu move
7. Actions: New deal, move
8. API integration: Optimistic stage patch with rollback
9. Endpoints: `GET pipelines`, `GET deals` +, `PATCH deals/{id}/stage`
10. Tables: pipeline, pipeline_stage, deal, company

#### C61. Pipeline stage settings (modal)
1. Name: Pipeline stage settings (modal)
2. Purpose: Ordered stages (FR-CRM-01)
3. Roles: Member+ (`crm.write`)
4. Components: Sortable list
5. Shows: Name, order, probability, kind
6. Interactions: Reorder by drag or buttons
7. Actions: Add, rename, remove
8. API integration: Mutations
9. Endpoints: `POST pipelines`, `PATCH pipelines/{id}` +
10. Tables: pipeline, pipeline_stage

#### C62. Create deal (modal)
1. Name: Create deal (modal)
2. Purpose: Company plus contacts (FR-CRM-02)
3. Roles: Member+
4. Components: Dialog form
5. Shows: Value, currency, stage, close date, owner
6. Interactions: Contact multi-select
7. Actions: Create
8. API integration: Mutation
9. Endpoints: `POST deals`
10. Tables: deal, deal_contact, company, contact

#### C63. Stage change reason (modal)
1. Name: Stage change reason (modal)
2. Purpose: Record reason (FR-CRM-06)
3. Roles: Member+
4. Components: Dialog
5. Shows: From, to
6. Interactions: Optional note; required text on lost if server says
7. Actions: Confirm
8. API integration: Patch
9. Endpoints: `PATCH deals/{id}/stage`
10. Tables: deal, activity

#### C64. Deal detail (`pipeline/deals/:id`)
1. Name: Deal detail (`pipeline/deals/:id`)
2. Purpose: Value, owner, notes, tasks, timeline (FR-CRM-07)
3. Roles: All; Member+ write
4. Components: Header, form, timeline
5. Shows: Deal fields, contacts, history
6. Interactions: Inline edit
7. Actions: Edit, add note/task, delete
8. API integration: Queries and mutations
9. Endpoints: `GET/PATCH/DELETE deals/{id}` +, `GET timeline/deal/{id}`, `POST notes` +
10. Tables: deal, deal_contact, activity, note, task

#### C65. Tasks and reminders (`tasks`)
1. Name: Tasks and reminders (`tasks`)
2. Purpose: Work list incl. LinkedIn/call (FR-CRM-04; FR-CHN-04, 05, 08)
3. Roles: All; Member+ write
4. Components: Table grouped by due date
5. Shows: Title, kind, owner, due, contact, deal
6. Interactions: Filter mine/overdue
7. Actions: Complete, reassign, open link
8. API integration: Query; optimistic complete
9. Endpoints: `GET tasks` +, `POST tasks`, `PATCH tasks/{id}` +, `POST channel-tasks`
10. Tables: task, contact, deal

#### C66. Task create/complete (modal)
1. Name: Task create/complete (modal)
2. Purpose: Owner, due date and completion note
3. Roles: Member+
4. Components: Dialog form
5. Shows: Task fields
6. Interactions: Due date picker with typed input
7. Actions: Save, complete
8. API integration: Mutation
9. Endpoints: `POST tasks`, `PATCH tasks/{id}` +
10. Tables: task, activity

### Insights and AI

#### C67. Deliverability dashboard (`deliverability`)
1. Name: Deliverability dashboard (`deliverability`)
2. Purpose: Health and alerts (FR-DLV-01, 05; FR-MBX-08)
3. Roles: All read; Admin+ act
4. Components: Health table, trend chart, alerts
5. Shows: Score, bounce, complaint, reply, warm-up cap, fixes
6. Interactions: Expand mailbox
7. Actions: Pause, throttle
8. API integration: Queries and guarded mutation
9. Endpoints: `GET mailboxes/{id}/health`, `GET domains/{id}/health`, `GET deliverability` +, `POST campaigns/{id}/throttle-or-pause`
10. Tables: mailbox, sending_domain, health_snapshot, deliverability_policy

#### C68. Deliverability thresholds and throttle confirm (modal)
1. Name: Deliverability thresholds and throttle confirm (modal)
2. Purpose: Auto-pause settings (FR-DLV-02 to 04; FR-SND-10)
3. Roles: Admin+ (`deliverability.manage`)
4. Components: Dialog form
5. Shows: Complaint limit below 0.30%, bounce, minimum score and sample
6. Interactions: Range validation
7. Actions: Save, confirm throttle
8. API integration: Mutations
9. Endpoints: `PATCH deliverability/policy` +, `POST campaigns/{id}/throttle-or-pause`
10. Tables: deliverability_policy, mailbox, campaign

#### C69. Seed placement test (modal)
1. Name: Seed placement test (modal)
2. Purpose: Team-owned seed inboxes only (FR-DLV-07, could)
3. Roles: Admin+
4. Components: Dialog, seed list
5. Shows: Placement results
6. Interactions: Only registered own inboxes
7. Actions: Run
8. API integration: Mutation
9. Endpoints: `POST deliverability/placement-tests` +
10. Tables: mailbox, send_job

#### C70. Analytics (`analytics`)
1. Name: Analytics (`analytics`)
2. Purpose: Metrics, funnel, breakdowns (FR-ANA-01 to 03)
3. Roles: All; Member+ export
4. Components: Tabs, charts with tables, date filters
5. Shows: Delivery counts, conversion, by mailbox/template/ICP/provider
6. Interactions: Filters in URL
7. Actions: Export CSV
8. API integration: Cached queries
9. Endpoints: `GET analytics/campaigns`, `/analytics/funnel`, `/analytics/breakdowns`, `/analytics/export`
10. Tables: send_job, delivery_event, campaign, lead, deal, provider_stat

#### C71. Arrange dashboard / summary email (modal)
1. Name: Arrange dashboard / summary email (modal)
2. Purpose: User layout and schedule (FR-ANA-04, 06)
3. Roles: Own layout; any member
4. Components: Sortable list, frequency select
5. Shows: Widgets and order
6. Interactions: Up/down buttons
7. Actions: Save
8. API integration: Mutation
9. Endpoints: `GET/PUT analytics/layout` +
10. Tables: dashboard_layout

#### C72. AI strategist (`strategist`)
1. Name: AI strategist (`strategist`)
2. Purpose: Goal entry and results (FR-AI-01, 03, 06, 07)
3. Roles: All read; Member+ run
4. Components: Goal form, tier and caps, run progress, suggestions
5. Shows: Summary, sources, spend, status
6. Interactions: Goal, weekly audit or anomaly start
7. Actions: Run
8. API integration: Create then poll
9. Endpoints: `POST strategist/runs`, `GET strategist/runs/{id}`, `GET strategist/runs` +
10. Tables: strategist_run, ai_trace, knowledge_chunk

#### C73. Approval queue (`strategist/approvals`)
1. Name: Approval queue (`strategist/approvals`)
2. Purpose: Review writes (FR-AI-04, 05)
3. Roles: All read; Admin+ (`strategist.approve`)
4. Components: List, before/after diff, payload editor
5. Shows: Action, preview, run
6. Interactions: Edit payload, comment
7. Actions: Approve, reject
8. API integration: Queries; 409 on stale
9. Endpoints: `GET approvals`, `POST approvals/{id}/approve`, `/approvals/{id}/reject`
10. Tables: approval_request, strategist_run

#### C74. Approve/reject/undo (modals)
1. Name: Approve/reject/undo (modals)
2. Purpose: Confirm AI actions (FR-AI-08)
3. Roles: Admin+ for approval
4. Components: AlertDialog
5. Shows: Consequence and scope
6. Interactions: Comment
7. Actions: Confirm
8. API integration: Mutation and invalidation
9. Endpoints: `POST approvals/{id}/approve|reject`, `POST actions/{id}/undo`
10. Tables: approval_request, ai_action_log

#### C75. Action log and traces (`strategist/log`)
1. Name: Action log and traces (`strategist/log`)
2. Purpose: Inputs, outputs, cost (FR-AI-08, 09, 12)
3. Roles: All read; traces Admin+
4. Components: Table, detail drawer, evaluation summary
5. Shows: Tool, status, cost, tokens
6. Interactions: Filter
7. Actions: Undo
8. API integration: Queries
9. Endpoints: `GET actions` +, `GET ai/traces` +, `POST actions/{id}/undo`
10. Tables: ai_action_log, ai_trace

#### C76. Knowledge base (`strategist/knowledge`)
1. Name: Knowledge base (`strategist/knowledge`)
2. Purpose: RAG documents (FR-AI-07)
3. Roles: Admin+ configure
4. Components: Table, add form
5. Shows: Title, chunks, date
6. Interactions: Paste or upload text
7. Actions: Add, delete
8. API integration: Mutations
9. Endpoints: `GET/POST strategist/knowledge` +, `DELETE strategist/knowledge/{id}` +
10. Tables: knowledge_document, knowledge_chunk

### Settings and integrations

#### C77. Mailboxes (`settings/mailboxes`)
1. Name: Mailboxes (`settings/mailboxes`)
2. Purpose: Connections and limits (FR-MBX-05 to 08)
3. Roles: All read; Admin+ manage
4. Components: Table, limit drawer
5. Shows: Provider, status, health, limit, warm-up, window, last sync
6. Interactions: Edit limits
7. Actions: Connect, edit, pause, sync, disconnect
8. API integration: Queries and mutations
9. Endpoints: `GET mailboxes` +, `PATCH mailboxes/{id}` +, `POST mailboxes/{id}/pause` +, `DELETE mailboxes/{id}`
10. Tables: mailbox, mailbox_token

#### C78. Connect OAuth mailbox (modal)
1. Name: Connect OAuth mailbox (modal)
2. Purpose: Google/Microsoft (FR-MBX-01)
3. Roles: Admin+ (`mailboxes.manage`)
4. Components: Provider buttons
5. Shows: Scopes requested, sandbox label
6. Interactions: Full-page redirect; return state shown
7. Actions: Start
8. API integration: Start then follow server URL
9. Endpoints: `POST mailboxes/oauth/{provider}/start`, `GET /oauth/callback`
10. Tables: mailbox, mailbox_token

#### C79. Connect SMTP/IMAP (modal)
1. Name: Connect SMTP/IMAP (modal)
2. Purpose: Credentials (FR-MBX-02)
3. Roles: Admin+
4. Components: Form
5. Shows: Host, port, security, user
6. Interactions: Password never prefilled
7. Actions: Connect
8. API integration: Mutation; secret not cached
9. Endpoints: `POST mailboxes/smtp`
10. Tables: mailbox, mailbox_token

#### C80. Disconnect mailbox (modal)
1. Name: Disconnect mailbox (modal)
2. Purpose: Revoke tokens (FR-MBX-07)
3. Roles: Admin+
4. Components: AlertDialog
5. Shows: Affected campaigns
6. Interactions: Confirm
7. Actions: Disconnect
8. API integration: Mutation
9. Endpoints: `DELETE mailboxes/{id}`
10. Tables: mailbox, mailbox_token, campaign

#### C81. Domains and DNS wizard (`settings/domains`)
1. Name: Domains and DNS wizard (`settings/domains`)
2. Purpose: SPF, DKIM, DMARC (FR-MBX-03, 04)
3. Roles: Admin+; all read
4. Components: Stepper, record table with copy buttons
5. Shows: Pass/fail, exact records, last check
6. Interactions: Copy record
7. Actions: Add domain, recheck
8. API integration: Check mutation
9. Endpoints: `GET/POST domains` +, `POST domains/{id}/check`, `GET domains/{id}/health`
10. Tables: sending_domain

#### C82. Sending rules (`settings/sending`)
1. Name: Sending rules (`settings/sending`)
2. Purpose: Window, jitter defaults, cooldown, warm-up (FR-SND-01; FR-DLV-04)
3. Roles: Admin+
4. Components: Form
5. Shows: Defaults and caps
6. Interactions: Validation
7. Actions: Save
8. API integration: Patch
9. Endpoints: `GET/PATCH /workspaces/{id}`, `PATCH mailboxes/{id}` +
10. Tables: workspace, mailbox, deliverability_policy

#### C83. Provider and AI keys (`settings/providers`)
1. Name: Provider and AI keys (`settings/providers`)
2. Purpose: Encrypted vault, model choice (FR-WS-08; FR-AI-10, 13)
3. Roles: Admin+ (`providers.manage`, `strategist.configure`)
4. Components: Table, model and autonomy form
5. Shows: Masked suffix, status
6. Interactions: Disable autonomous
7. Actions: Save, delete
8. API integration: Queries; no secret in cache
9. Endpoints: `GET enrichment/credentials` +, `GET/PATCH ai/config` +, `PATCH /workspaces/{id}`
10. Tables: provider_credential, llm_model_config, workspace

#### C84. Add/rotate provider secret (modal)
1. Name: Add/rotate provider secret (modal)
2. Purpose: Store Apollo, Hunter, PDL, LLM, Twilio keys
3. Roles: Admin+
4. Components: Write-only field
5. Shows: Provider, label
6. Interactions: Cleared on close
7. Actions: Save
8. API integration: Mutation
9. Endpoints: `POST enrichment/credentials` +, `DELETE enrichment/credentials/{id}` +
10. Tables: provider_credential

#### C85. Channels and consent (`settings/channels`)
1. Name: Channels and consent (`settings/channels`)
2. Purpose: Twilio setup and consent overview (FR-CHN-01 to 03)
3. Roles: All read; Admin+ configure
4. Components: Status panel, consent table
5. Shows: Sender, opt-outs
6. Interactions: Filter
7. Actions: Configure
8. API integration: Queries
9. Endpoints: `GET channels/consents` +, `POST contacts/{id}/consent`
10. Tables: contact_channel_consent, sms_message, provider_credential

#### C86. Suppression list (`settings/suppression`)
1. Name: Suppression list (`settings/suppression`)
2. Purpose: Manage blocks (FR-CMP-01, 10)
3. Roles: All read; Admin+ (`compliance.manage`)
4. Components: Table, add dialog, CSV import dialog
5. Shows: Email, reason, source, date
6. Interactions: Preview import errors
7. Actions: Add, import, remove (confirm)
8. API integration: Queries and mutations
9. Endpoints: `GET/POST compliance/suppressions` +, `DELETE compliance/suppressions/{id}` +, `POST compliance/suppressions/import` +
10. Tables: suppression_entry, audit_event

#### C87. Privacy requests (`settings/privacy`)
1. Name: Privacy requests (`settings/privacy`)
2. Purpose: DSAR and retention (FR-CMP-06, 07)
3. Roles: Admin+
4. Components: Table, request dialog with typed confirmation
5. Shows: Email, kind, status, result
6. Interactions: Choose export or delete
7. Actions: Submit, download
8. API integration: Mutation; status query
9. Endpoints: `GET privacy/requests` +, `POST privacy/requests`
10. Tables: data_subject_request, contact, workspace

#### C88. API keys and docs (`settings/api-keys`)
1. Name: API keys and docs (`settings/api-keys`)
2. Purpose: Scoped REST keys (FR-INT-01 to 03)
3. Roles: Admin+ (`integrations.manage`)
4. Components: Table, OpenAPI link, Zapier/n8n guidance (FR-INT-05)
5. Shows: Label, prefix, scopes, rate limit, last used
6. Interactions: Copy
7. Actions: Create, rotate, revoke
8. API integration: Queries
9. Endpoints: `GET/POST api-keys`, `/openapi.json`
10. Tables: api_key

#### C89. Create key / show once / revoke (modals)
1. Name: Create key / show once / revoke (modals)
2. Purpose: Handle key secret
3. Roles: Admin+
4. Components: Dialog, copy field, AlertDialog
5. Shows: Full key once only
6. Interactions: Secret discarded on close
7. Actions: Create, revoke
8. API integration: Mutation response kept in component state
9. Endpoints: `POST api-keys`, `DELETE api-keys/{id}` +
10. Tables: api_key

#### C90. Webhooks (`settings/webhooks`)
1. Name: Webhooks (`settings/webhooks`)
2. Purpose: Signed events (FR-INT-04)
3. Roles: Admin+
4. Components: Table, delivery log
5. Shows: URL, events, attempts, status
6. Interactions: Expand delivery
7. Actions: Test, disable
8. API integration: Queries
9. Endpoints: `GET webhooks` +, `POST webhook-endpoints/test`
10. Tables: webhook_endpoint, webhook_delivery

#### C91. Webhook editor and HubSpot sync (modal)
1. Name: Webhook editor and HubSpot sync (modal)
2. Purpose: Configure endpoint; HubSpot (FR-INT-06, could)
3. Roles: Admin+
4. Components: Dialog form
5. Shows: Signing secret once; sync status
6. Interactions: SSRF errors shown
7. Actions: Save, delete, sync
8. API integration: Mutations
9. Endpoints: `POST webhooks`, `PATCH/DELETE webhooks/{id}` +, `POST integrations/hubspot/sync` +
10. Tables: webhook_endpoint, provider_credential

### Platform administration (separate shell, platform staff only)

#### C92. Workspaces and usage (`/platform-admin`)
1. Name: Workspaces and usage (`/platform-admin`)
2. Purpose: Oversight (FR-ADM-01, 05)
3. Roles: Platform staff only; not a workspace role
4. Components: Table, detail drawer
5. Shows: Workspace, plan, usage, status
6. Interactions: Search
7. Actions: Suspend, restore
8. API integration: Separate query namespace; non-staff get 403
9. Endpoints: `GET /platform/workspaces`, `PATCH /platform/workspaces/{id}` +
10. Tables: workspace, usage_ledger_entry, workspace_entitlement, platform_staff_membership

#### C93. Feature flags (`/platform-admin/flags`)
1. Name: Feature flags (`/platform-admin/flags`)
2. Purpose: Per-workspace flags (FR-ADM-02)
3. Roles: Platform staff only; not a workspace role
4. Components: Table with switches
5. Shows: Flag, scope, state
6. Interactions: Toggle with confirm
7. Actions: Update
8. API integration: Separate query namespace; non-staff get 403
9. Endpoints: `GET /platform/feature-flags` +, `PATCH /platform/feature-flags`
10. Tables: feature_flag, workspace

#### C94. System health and jobs (`/platform-admin/health`)
1. Name: System health and jobs (`/platform-admin/health`)
2. Purpose: Queues, providers, retry (FR-ADM-03, 06)
3. Roles: Platform staff only; not a workspace role
4. Components: Status tables, alerts list
5. Shows: Queue depth, provider errors, failed jobs
6. Interactions: Auto refresh
7. Actions: Retry
8. API integration: Separate query namespace; non-staff get 403
9. Endpoints: `GET /platform/health`, `POST /platform/jobs/{id}/retry` +
10. Tables: job_alert, send_job, webhook_delivery, platform_setting

#### C95. Abuse and domain blocks (`/platform-admin/abuse`)
1. Name: Abuse and domain blocks (`/platform-admin/abuse`)
2. Purpose: Review flags (FR-CMP-08, 11)
3. Roles: Platform staff only; not a workspace role
4. Components: Tables, block dialog
5. Shows: Flag kind, detail, blocked domains
6. Interactions: Review
7. Actions: Resolve, block, unblock
8. API integration: Separate query namespace; non-staff get 403
9. Endpoints: `GET /platform/abuse-flags` +, `GET/POST /platform/domain-blocks` +
10. Tables: abuse_flag, global_domain_block

#### C96. Kill switch (page panel and modal)
1. Name: Kill switch (page panel and modal)
2. Purpose: Stop all sends and AI actions (FR-ADM-04)
3. Roles: Platform staff only; not a workspace role
4. Components: Status banner, typed-confirmation dialog
5. Shows: State, who, when, reason
6. Interactions: Type confirmation phrase
7. Actions: Engage, release
8. API integration: Separate query namespace; non-staff get 403
9. Endpoints: `POST /platform/kill-switch`, `GET /platform/health`
10. Tables: platform_setting, audit_event

### Technically necessary shared screens

#### C97. Route states: 403, 404, error boundary, offline
1. Name: Route states: 403, 404, error boundary, offline
2. Purpose: Fail safely
3. Roles: Everyone
4. Components: Message panel
5. Shows: Reason, request ID
6. Interactions: Retry or go home
7. Actions: Retry, navigate
8. API integration: Client maps error codes
9. Endpoints: None (renders API errors)
10. Tables: None

#### C98. Session expired / re-login (modal)
1. Name: Session expired / re-login (modal)
2. Purpose: Recover from idle expiry without losing form input (FR-WS-12)
3. Roles: Signed-in user
4. Components: Dialog with login form
5. Shows: Expiry notice
6. Interactions: Traps focus
7. Actions: Log in, leave
8. API integration: On 401; retry only safe reads
9. Endpoints: `POST /auth/login`, `GET /auth/me` +
10. Tables: app_user, workspace

#### C99. Discard unsaved changes (modal)
1. Name: Discard unsaved changes (modal)
2. Purpose: Protect edits
3. Roles: Any editor
4. Components: AlertDialog
5. Shows: What will be lost
6. Interactions: Route blocker
7. Actions: Stay, discard
8. API integration: None
9. Endpoints: None
10. Tables: None

## Verification targets
- Playwright core journey: register, verify, create workspace, ICP, import, enrich, campaign dry run, schedule (sandbox), reply, review, deal.
- Role matrix component tests; keyboard-only pass; layouts checked at 375, 768 and 1280 px; 10k-row table timing under 2 s with server pagination (NFR-PERF-01).
- A test or lint rule that rejects gradient utilities and emoji in `src/`.
