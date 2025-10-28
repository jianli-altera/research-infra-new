'use client';

import { useAuth } from '@/lib/auth/AuthProvider';
import { BookOpen, Grid3X3, Settings } from 'lucide-react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

export function Navbar() {
  const { user, logout } = useAuth();
  const pathname = usePathname();

  // Only allow editing for users with @altera.al email addresses
  const canEdit = user?.email?.endsWith('@altera.al') ?? false;

  return (
    <div className="border-b bg-white px-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-6">
          <h1 className="py-3 text-xl font-semibold text-gray-900">Benchmark Dashboard</h1>
          <nav className="flex items-center gap-4">
            <Link
              href="/"
              className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                pathname === '/'
                  ? 'bg-excelgreen/10 text-excelgreen'
                  : 'text-gray-700 hover:bg-gray-100'
              }`}
            >
              <Settings className="h-4 w-4" />
              Dashboard
            </Link>
            <Link
              href="/tasks"
              className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                pathname === '/tasks'
                  ? 'bg-excelgreen/10 text-excelgreen'
                  : 'text-gray-700 hover:bg-gray-100'
              }`}
            >
              <Grid3X3 className="h-4 w-4" />
              Task Management
            </Link>
            <Link
              href="/docs"
              className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                pathname === '/docs'
                  ? 'bg-excelgreen/10 text-excelgreen'
                  : 'text-gray-700 hover:bg-gray-100'
              }`}
            >
              <BookOpen className="h-4 w-4" />
              API Docs
            </Link>
          </nav>
        </div>
        <div className="flex items-center gap-4">
          {user?.email && <span className="text-sm text-gray-600">{user.email}</span>}
          {canEdit && (
            <span className="bg-excelgreen/10 text-excelgreen rounded px-2 py-0.5 text-xs">
              Can Edit
            </span>
          )}
          <button
            onClick={logout}
            className="rounded-lg bg-gray-200 px-4 py-1.5 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-300"
          >
            Sign Out
          </button>
        </div>
      </div>
    </div>
  );
}
