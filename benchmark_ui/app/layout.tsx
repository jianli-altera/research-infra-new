import { AuthProvider } from '@/lib/auth/AuthProvider';
import { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'DevTools - Shortcut Benchmark',
  description: 'Cloud-powered benchmark testing and visualization for Excel AI automation'
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
