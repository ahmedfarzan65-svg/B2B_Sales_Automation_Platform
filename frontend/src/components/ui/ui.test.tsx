import type { ColumnDef } from "@tanstack/react-table";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { WorkspaceContext, type Workspace } from "@/auth/workspace";
import { Button } from "./Button";
import { DataTable, type DataTableProps } from "./DataTable";
import { ConfirmDialog } from "./Dialog";
import { useTableState } from "./useTableState";

const viewer = { current_user_role: "viewer", permissions: ["members.read"] } as unknown as Workspace;

describe("Button permission", () => {
  it("stays visible, inert and explains why", async () => {
    const onClick = vi.fn();
    render(
      <WorkspaceContext.Provider value={viewer}>
        <Button permission="members.manage" onClick={onClick}>Invite</Button>
      </WorkspaceContext.Provider>,
    );
    const button = screen.getByRole("button", { name: "Invite" });
    expect(button).toHaveAttribute("aria-disabled", "true");
    await userEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
    await userEvent.tab();
    await userEvent.tab({ shift: true });
    expect((await screen.findAllByText("Only owners and admins can do this.")).length).toBeGreaterThan(0);
  });
});

describe("ConfirmDialog", () => {
  it("needs the exact phrase and shows failures", async () => {
    const onConfirm = vi.fn().mockRejectedValue(new Error("Nope"));
    render(<ConfirmDialog open title="Delete Acme?" consequence="Gone." confirmLabel="Delete" typeToConfirm="Acme" onConfirm={onConfirm} />);
    const confirm = screen.getByRole("button", { name: "Delete" });
    expect(confirm).toHaveAttribute("aria-disabled", "true");
    await userEvent.type(screen.getByRole("textbox"), "Acme");
    await userEvent.click(confirm);
    expect(onConfirm).toHaveBeenCalledOnce();
    expect(await screen.findByText("Nope")).toBeInTheDocument();
  });
});

interface Row { id: string; name: string }
const columns: ColumnDef<Row>[] = [{ accessorKey: "name", header: "Name", meta: { sortKey: "name" } }];

function Table(props: Partial<DataTableProps<Row>>) {
  const state = useTableState();
  return (
    <>
      <output>{JSON.stringify(state.params)}</output>
      <DataTable label="Things" columns={columns} rows={[{ id: "1", name: "Alpha" }]} state={state} getRowId={(r) => r.id}
        empty={{ title: "No things yet" }} searchPlaceholder="Search things" {...props} />
    </>
  );
}
const show = (props: Partial<DataTableProps<Row>> = {}, url = "/") =>
  render(<MemoryRouter initialEntries={[url]}><Table {...props} /></MemoryRouter>);

describe("DataTable", () => {
  it("sorts and pages through URL state", async () => {
    show({ meta: { page: 1, page_size: 50, total: 120, pages: 3 } });
    await userEvent.click(screen.getByRole("button", { name: "Name" }));
    expect(screen.getByText(/"ordering":"name"/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByText(/"page":2/)).toBeInTheDocument();
  });

  it("separates empty from filtered-out and error", () => {
    const first = show({ rows: [] });
    expect(screen.getByText("No things yet")).toBeInTheDocument();
    first.unmount();
    const second = show({ rows: [] }, "/?q=zz");
    expect(screen.getByText("No matches")).toBeInTheDocument();
    second.unmount();
    show({ error: new Error("Broken"), rows: undefined });
    expect(screen.getByRole("alert")).toHaveTextContent("Broken");
  });

  it("offers bulk actions for selected rows", async () => {
    show({ bulkActions: (ids) => <span>act on {ids.join()}</span> });
    await userEvent.click(screen.getByRole("checkbox", { name: "Select row" }));
    expect(screen.getByText("act on 1")).toBeInTheDocument();
  });
});
