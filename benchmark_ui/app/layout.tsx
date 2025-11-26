import { Navbar } from '@/components/Navbar';
import { SWRProvider } from '@/components/providers/SWRProvider';
import { AuthProvider } from '@/lib/auth/AuthProvider';
import { Metadata } from 'next';
import { Toaster } from 'sonner';
import './globals.css';

export const metadata: Metadata = {
  title: 'DevTools - Shortcut Benchmark',
  description: 'Cloud-powered benchmark testing and visualization for Excel AI automation'
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <SWRProvider>
          <AuthProvider>
            <div className="flex h-screen flex-col">
              <Navbar />
              <div className="flex-1 overflow-hidden">{children}</div>
            </div>
            <Toaster position="bottom-right" richColors />
          </AuthProvider>
        </SWRProvider>
      </body>
    </html>
  );
}
