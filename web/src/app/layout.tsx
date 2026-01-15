import './globals.css';
import type { Metadata } from 'next';
import ClientRoot from './client-root';

export const metadata: Metadata = {
  title: '站站——超级无敌聪明闲聊小助手',
  description: '支持深色模式的闲聊助手'
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <body className="min-h-full bg-white text-gray-900 dark:bg-[#0b1220] dark:text-gray-200">
        <ClientRoot>{children}</ClientRoot>
      </body>
    </html>
  );
}
