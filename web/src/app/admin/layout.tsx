import type { Metadata } from 'next';
import { Suspense } from 'react';
import { AdminShell } from '@/features/admin/shell';

export const metadata: Metadata = {
  title: { default: 'Alua Console', template: '%s · Alua Console' },
  robots: { index: false, follow: false },
};

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <AdminShell>
      <Suspense fallback={null}>{children}</Suspense>
    </AdminShell>
  );
}
