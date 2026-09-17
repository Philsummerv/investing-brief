import { vi } from "vitest";

// Minimal stand-in for the service-role Supabase client used by the unsubscribe code paths.
// Supports exactly the chains those paths use and records every write.

export type FakeProfile = { email: string | null; email_unsubscribed: boolean };

export type FakeAdminOptions = {
  profile: FakeProfile | null;
  selectError?: { message: string } | null;
  insertError?: { message: string } | null;
  updateError?: { message: string } | null;
  /** Throw on any write: proves a code path is read-only. */
  readOnly?: boolean;
};

export function fakeAdmin(options: FakeAdminOptions) {
  const inserts: { table: string; row: Record<string, unknown> }[] = [];
  const updates: { table: string; values: Record<string, unknown>; filter: [string, unknown] }[] = [];
  const selects: { table: string; columns: string; filter: [string, unknown] }[] = [];

  const writeGuard = (op: string) => {
    if (options.readOnly) throw new Error(`unexpected ${op} on a read-only path`);
  };

  const client = {
    from: vi.fn((table: string) => ({
      select: (columns: string) => ({
        eq: (column: string, value: unknown) => ({
          maybeSingle: async () => {
            selects.push({ table, columns, filter: [column, value] });
            return { data: options.selectError ? null : options.profile, error: options.selectError ?? null };
          },
        }),
      }),
      insert: async (row: Record<string, unknown>) => {
        writeGuard("insert");
        inserts.push({ table, row });
        return { error: options.insertError ?? null };
      },
      update: (values: Record<string, unknown>) => ({
        eq: async (column: string, value: unknown) => {
          writeGuard("update");
          updates.push({ table, values, filter: [column, value] });
          return { error: options.updateError ?? null };
        },
      }),
      delete: () => {
        writeGuard("delete");
        throw new Error("delete is not supported by the fake");
      },
    })),
  };

  return { client, inserts, updates, selects };
}
